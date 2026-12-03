"""ptslib — is a PTS reading valid Pāli? Against the lexicon of three dictionaries.

Jorge, 2026-11-01: "create a small library in python called ptslib(), ptslib receives
a word like 'dukkha' and returns lectura válida. 'duakdjbn' lectura no encontrada, and
'dukkhka' returns wr (wrong reading), or prob. wr. For this you must extract the lexicon (all
the possible words) from the CPD, DOP and PED dictionaries."

    >>> from ptslib import ptslib
    >>> ptslib('dukkha')
    'lectura válida'
    >>> ptslib('dukkhka')
    'wr'
    >>> ptslib('duakdjbn')
    'lectura no encontrada'

`ptslib(palabra, detalle=True)` also returns the closest word of the lexicon, the
distance and which dictionary it comes from.

**The lexicon** comes from the three StarDict dictionaries in the configured
`dictionaries` directory (only read; `FOUREDITIONS_DICTIONARIES` overrides it):

- **CPD**, *A Critical Pāli Dictionary* (version of collected text; a–kh only);
- **DOP**, *A Dictionary of Pāli* by Margaret Cone (a–bh), with its referred forms (`.syn`);
- **PED**, the PTS's *Pali-English Dictionary* (Rhys Davids and Stede, 2021 revision).

From each are taken **the lemmas** and **the Pāli forms the body of the entries quotes**
(«dukkhaṃ», «vedanāhi», the compounds of each article), and from the DOP those it writes with the
tilde, rebuilt whole (`~ena` under `kāya` = `kāyena`; see `tilde_forms`), because the lemmas alone leave out
every inflected form. From the body are discarded: what goes in brackets (the etymology, with its
Sanskrit), words with a capital (abbreviations of works, names), those carrying letters
Pāli does not have, the abbreviated or split ones (`°ṃ`, `ekanta°`, `gacchey-`), those that are English words (list of
lemmas of the Babylon English-Spanish dictionary, in the same folder), those ending in a
consonant other than `ṃ`, `m` or `n`, and those starting with a double consonant. Compound hyphens are
removed (`akkhi-chidda` = `akkhichidda`) and `ṁ` is read `ṃ`.

**The readings the DOP gives as erroneous** (Jorge, 2026-11-01: "Cone uses wr for wrong
lectures, and prob. wr. for prob. error… sometimes she gives the correct reading, but not always"):
Cone flags them in four ways — «ajarena in Ee at Spk I 93, 9 is prob. wr for ajīraṇena»,
«X is an occasional wr for Y», «Ee wr kuṭo», «Ce, Ee kilesāvassanena, prob. wr» —. They are collected
with their verdict (`wr` or `prob. wr`), the correct one when she gives it and the article; the erroneous one is
the last run of Pāli words before the site, of four words at most (more is a quotation
of the commentary and is not recorded), and **it does not enter the lexicon as a valid form**. `dop_errata(w)`
gives them. The four «wr.» notes of the CPD are not collected, nor is the CPD's tilde rebuilt.

**Each note of Cone's holds for its passage** (Jorge, 2026-11-01: "Cone gives an error for a
specific passage. the same word may work fine elsewhere"): with each erratum
the citation the note gives is kept («in Ee at M III 1, 16», or the one preceding the parenthesis:
«A I 49, 10 (… Ee wr X)»), and `ptslib(w, pasaje='A I 49')` gives Cone's verdict only if
the note is of that passage (work, volume and page as Cone cites them). Without `pasaje`, or in
another, the note does not count: the word is judged by the lexicon and the distance, and the note goes in the
detail. A note citing no passage («X is an occasional wr for Y») is never applied. A
word the DOP only carries in its «wr» notes does not count as valid because of that.

**The verdict** of a word not in the lexicon is by edit distance
(Levenshtein) to the closest word of the lexicon:

- at 1 change, in a word of 5 letters or more: `wr` (wrong reading);
- at 2 changes in one of 6 or more, or at 1 in a shorter one: `prob. wr`;
- further: `lectura no encontrada`.

**What it does not see**: a valid inflected form no dictionary quotes comes out `wr` or
`prob. wr` if it is one or two changes from another form (`dukkhassa` against `dukkhāya`); the CPD
and the DOP do not go beyond kh and bh; an erratum giving another valid word comes out valid; and the
forms of the body may include something that is not Pāli and was not detected (English not in the
list, Sanskrit outside the brackets). The thresholds are a choice, not a measurement.

The lexicon is built the first time (almost two minutes) and kept in `ptslib-lexico.tsv`, next to
this module (derived, not versioned); `python3 ptslib.py --construir` rebuilds it.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import functools
import gzip
import html
import os
import re
import struct
import sys
import unicodedata

DICTIONARIES = resource_path('dictionaries', 'dictionaries')
#: `(key, path without extension)`
SOURCES = (
    ('CPD', 'critical-pali-dictionary/cpd-texto-reunido/cpd'),
    ('DOP', '02-DOP/cone'),
    ('PED', 'PTSPED-2021/PTSPED-2021'),
)
ENGLISH = 'stardict-babylon-Babylon_English_Spanish-2.4.2/Babylon_English_Spanish'
LEXICON = project_path('ptslib-lexico.tsv')

VALID = 'lectura válida'
NOT_FOUND = 'lectura no encontrada'
WR = 'wr'
PROB_WR = 'prob. wr'

_LETTERS = 'aāiīuūeokgṅcjñṭḍṇtdnpbmyrlvshḷṃ'
_PALI = re.compile(f'[{_LETTERS}]+')
_TOKEN = re.compile(r"[^\W\d_]+(?:-[^\W\d_]+)*", re.U)


def normalize(word: str) -> str:
    """The form compared with: NFC, lower case, `ṁ` → `ṃ`, without hyphens or apostrophes."""
    t = unicodedata.normalize('NFC', word or '').strip().lower()
    t = t.replace('ṁ', 'ṃ').replace('ŋ', 'ṃ')
    return re.sub(r"[-’'‘·­]", '', t)


def _is_pali(w: str) -> bool:
    return len(w) >= 2 and _PALI.fullmatch(w) is not None


_CONS = 'kgṅcjñṭḍṇtdnpbmyrlvshḷ'


def _possible_form(w: str) -> bool:
    """For the body's forms: a Pāli word ends in a vowel or in `ṃ` (or in the `m`/`n`
    with which the PTS writes the niggahīta) and does not start with a double consonant. Left out are
    English the list lacks (`peculiarities`), Sanskrit roots (`vah`) and pieces
    split at a line change (`jjhāne`)."""
    if w[-1] in _CONS and w[-1] not in 'mn':
        return False
    return not (len(w) > 1 and w[0] in _CONS and w[0] == w[1])


def _index(path: str) -> list:
    """`[(word, offset, size)]` of a StarDict `.idx` (32-bit integers)."""
    b = open(path, 'rb').read()
    out, i = [], 0
    while i < len(b):
        j = b.index(b'\0', i)
        o, s = struct.unpack('>II', b[j + 1:j + 9])
        out.append((b[i:j].decode('utf-8', 'replace'), o, s))
        i = j + 9
    return out


def _synonyms(path: str) -> list:
    """The forms of a StarDict `.syn` (or `.syn.dz`)."""
    if os.path.exists(path):
        b = open(path, 'rb').read()
    elif os.path.exists(path + '.dz'):
        b = gzip.open(path + '.dz').read()
    else:
        return []
    out, i = [], 0
    while i < len(b):
        j = b.index(b'\0', i)
        out.append(b[i:j].decode('utf-8', 'replace'))
        i = j + 5
    return out


def _text(htm: str) -> str:
    """The text of an article: without `<head>`, without marks, without what goes in brackets."""
    t = re.sub(r'<head>.*?</head>|<style>.*?</style>', ' ', htm, flags=re.S)
    # `<b>~</b>ino`, `~<b>ino</b>`: the ending goes glued to the tilde even if a mark cuts it
    t = re.sub(r'~(?:\s*<[^>]+>)+', '~', t)
    t = re.sub(r'(?:<[^>]+>\s*)+~', ' ~', t)
    t = re.sub(r'<[^>]+>', ' ', t)
    t = html.unescape(t)
    return re.sub(r'\[[^\]]*\]', ' ', t)


@functools.lru_cache(maxsize=None)
def _english() -> frozenset:
    path = os.path.join(DICTIONARIES, ENGLISH + '.idx')
    if not os.path.exists(path):
        return frozenset()
    return frozenset(w.lower() for w, _, _ in _index(path))


def construye() -> tuple:
    """`({word: {dictionary: 'lema' | 'texto'}}, [(erroneous, correct, prob, article)])`
    of the three dictionaries; the errata are those the DOP flags (`_dop_errors`)."""
    english = _english()
    lex: dict = collections.defaultdict(dict)
    erratas: set = set()
    for key, base in SOURCES:
        path = os.path.join(DICTIONARIES, base)
        idx = _index(path + '.idx')
        for w, _, _ in idx:
            w = normalize(w.lstrip('√'))
            w = re.sub(r'\d+$', '', w)
            if _is_pali(w):
                lex[w][key] = 'lema'
        for w in (_synonyms(path + '.syn') if key != 'PED' else ()):   # the PED's are Velthuis
            w = normalize(w)
            if _is_pali(w):
                lex[w].setdefault(key, 'lema')
        body = gzip.open(path + '.dict.dz').read()
        known = ({normalize(w) for w, _, _ in idx} | {normalize(w) for w in _synonyms(path + '.syn')}
                     if key == 'DOP' else set())
        for art, o, s in idx:
            htm = body[o:o + s].decode('utf-8', 'replace')
            for lemma, head, chunk in (_dop_sections(htm, known) if key == 'DOP'
                                        else [(None, None, htm)]):
                text = _text(chunk)
                if key == 'DOP':
                    text, errors = _dop_errors(text, lemma, head)
                    for form, correct, prob, passages in errors:
                        erratas.add((form, correct, prob, art, passages))
                    if lemma:
                        for w in _tildes(text, lemma):
                            if _is_pali(w) and _possible_form(w):
                                lex[w].setdefault(key, 'texto')
                for m in _TOKEN.finditer(text):
                    raw = m.group(0)
                    if raw[0].isupper():                   # works, names, start of sentence
                        continue
                    a, z = m.start(), m.end()
                    if text[a - 1:a] in '°º-~' or text[z:z + 1] in '°º-~':   # abbreviated or split
                        continue
                    w = normalize(raw)
                    if not _is_pali(w) or w in english or not _possible_form(w):
                        continue
                    lex[w].setdefault(key, 'texto')
    return dict(lex), sorted(erratas)


#: the circumflexed vowel with which the DOP writes the fusion of two vowels at the juncture
#: (`kāya` + `° ânugatika` = `kāyānugatika`)
_FUSION = {'â': 'ā', 'î': 'ī', 'û': 'ū', 'ê': 'e', 'ô': 'o'}
_VOWELS = 'aāiīuūeo'


def _dop_lemma(t: str) -> str:
    """A DOP lemma in the comparison form: without superscripts, without the optional letter
    in parentheses (`ânupassi(n)` → `ânupassi`), without marks."""
    t = html.unescape(re.sub(r'<[^>]+>', '', t))
    t = re.sub(r'\([^)]*\)|[¹²³⁴⁵⁶⁷⁸⁹⁰\d]', '', t)
    return t.strip().lower().replace('ṁ', 'ṃ')


def _compound(head: str, chunk: str, elide: bool) -> str:
    if chunk[:1] in _FUSION:
        return normalize(head[:-1] + _FUSION[chunk[0]] + chunk[1:])
    return normalize((head[:-1] if elide else head) + chunk)


def _dop_sections(htm: str, known) -> list:
    """`[(lemma, head, html)]` of a DOP article, one per section (Jorge, 2026-11-01:
    "sometimes DoP creates a word, but then below comes what follows, forming a single one").

    The first section is that of the article's lemma (the `cabeza`); each subsection
    (`<span class="subsense">`) is opened by a compound written from it —
    `° <b>ânugatika</b>` (vowel fusion: `kāyānugatika`), `°’-<b>anvaya</b>` (with
    elision: `kāyanvaya`), `°-<b>x</b>` or `° <b>x</b>` (union: head + x),
    `(cat)-<b>ūha</b>` (another stem: `catūha`) or a whole `<b>x</b>`—. A rebuilt lemma that
    is not in the DOP's index (`conocidas`) stays `None`: its section gives no tilde
    forms."""
    m = re.search(r'id="gd3form_lem" class="lemma">(.*?)</span>', htm)
    head = _dop_lemma(m.group(1)) if m else ''
    out = []
    for i, chunk in enumerate(re.split(r'(?=<span id="\d+" class="subsense)', htm)):
        lemma = normalize(head)
        if i:
            c = re.match(r'<span[^>]*>\s*(°)\s*(’)?\s*-?\s*<b>(.*?)</b>', chunk)
            t = re.match(r'<span[^>]*>\s*\(([^)<]+)\)\s*-\s*<b>(.*?)</b>', chunk)
            e = re.match(r'<span[^>]*>\s*<b>(.*?)</b>', chunk)
            if c:
                lemma = _compound(head, _dop_lemma(c.group(3)), bool(c.group(2)))
            elif t:
                lemma = normalize(_dop_lemma(t.group(1)) + _dop_lemma(t.group(2)))
            elif e:
                lemma = normalize(_dop_lemma(e.group(1)))
        out.append((lemma if lemma in known else None, normalize(head), chunk))
    return out


def _of_tilde(lemma: str, hyphen: str, end: str) -> str:
    """`~ena` under `kāya` is `kāyena` (the lemma without its final vowel plus the ending),
    `~-ttā` is `kāyattā` (the lemma plus what follows), `~` alone is the lemma."""
    end = normalize(end)
    if hyphen or not end:
        return lemma + end
    return (lemma[:-1] if lemma[-1] in _VOWELS else lemma) + end


def _tildes(text: str, lemma: str) -> list:
    """The forms the DOP writes with the tilde in a section, whole."""
    return [_of_tilde(lemma, x.group(1), x.group(2)) for x in re.finditer(r'~(-?)([^\W\d_]*)', text)]


def tilde_forms(htm: str, known) -> list:
    """The tilde forms of a DOP article, whole (see `_dop_sections`)."""
    return [w for lemma, _, chunk in _dop_sections(htm, known) if lemma
            for w in _tildes(_text(chunk), lemma)]


def _abbreviated(word: str, lemma, head) -> str:
    """A word of a DOP reading, whole: `~e` with the section's lemma, `°-x`,
    `° x`, `°’-x` and `° âx` with the article's head. `''` if it cannot be done."""
    p = word.strip(' .,:;!?"“”‘')
    p = p.replace('(', '').replace(')', '')
    m = re.fullmatch(r'~(-?)([^\W\d_]*)', p)
    if m:
        return _of_tilde(lemma, m.group(1), m.group(2)) if lemma else ''
    m = re.fullmatch(r'°(’)?-?(.+)', p)
    if m:
        return _compound(head, m.group(2), bool(m.group(1))) if head else ''
    if '…' in p or '~' in p or '°' in p:
        return ''
    return normalize(p)


_SIGLUM = r'(?:[BCEKMNS]e(?:\s*,\s*[BCEKMNS]e)*)'
_END = r'(?=\s*[;)—]|\s*$)'
#: where the DOP says a reading is erroneous (Jorge, 2026-11-01: "Cone uses wr for wrong
#: lectures, and prob. wr. for prob. error… sometimes she gives the correct reading, but not
#: always"), in the order they are searched; each with the groups (erroneous, prob, correct)
_ERRORS = (
    # `ajarena in Ee at Spk I 93, 9 is prob. wr for ajīraṇena (Be, Ce, Se so)`
    (re.compile(r'(?:^|(?<=[;—(]))\s*([^;—()]+?)\s+in\s+' + _SIGLUM + r'\s+at\s+[^;—()]*?\bis\s+'
                r'(?:an\s+occasional\s+|a\s+)?(prob\.\s*)?wr\b\.?(?:\s+for\s+([^;—()]+?))?'
                r'(?:\s+q\.?\s*v\.?)?' + r'(?=\s*[;—(]|\s*$)'), (1, 2, 3)),
    # `°-(m)mahābhūtika is an occasional wr for cātu(m)mahābhūtika qv`
    (re.compile(r'(?:^|(?<=[;—(]))\s*([^;—()]+?)\s+is\s+(?:an\s+occasional\s+|a\s+)?(prob\.\s*)?'
                r'wr\b\.?\s+for\s+([^;—()]+?)(?:\s+q\.?\s*v\.?)?(?=\s*[;—(]|\s*$)'), (1, 2, 3)),
    # `Ee wr kuṭo`, `Ee prob. wr X`
    (re.compile(r'\b' + _SIGLUM + r'\s+(prob\.\s*)?wr\b\.?\s+([^;()—]+?)' + _END), (2, 1, None)),
    # `Ce, Ee kilesāvassanena, prob. wr`
    (re.compile(r'\b' + _SIGLUM + r'\s+([^;()—]+?),\s*(prob\.\s*)?wr\b\.?' + _END), (1, 2, None)),
)


#: what follows the reading and is not it: the site («in Ee at Ja V 191», «in eds at»),
#: a reference («see», «cf.»)
_TAIL = re.compile(r'\s+(?:in\s+(?:' + _SIGLUM + r'|eds?|all\s+eds|mss?)\b|at\s+[A-Z]|see\b|cf\b).*$', re.I)
_WORD_LIMIT = 4
#: sigla left loose in front of the erratum («Ee anabhisaṅkhacca, wr»)
_NOT_READING = frozenset({'ee', 'be', 'ce', 'se', 'ke', 'me', 'ne', 'eds'})


def _reading(text: str, lemma, head, *, del_final: bool) -> str:
    """The reading the DOP quotes, in whole Pāli words. The erroneous one is the last run
    of Pāli words before the site (`del_final`: «2 uddissati» → `uddissati`); the correct one,
    the first («bāḷhaṃ see K.R. Norman» → `bāḷhaṃ`). More than `_WORD_LIMIT` words is a
    commentary quotation, not a reading: not recorded."""
    text = _TAIL.sub('', text)
    ws = text.split()
    if del_final:
        ws = ws[::-1]
    run = []
    for w in ws:
        x = _abbreviated(w, lemma, head)
        if not x or not all(_is_pali(y) and y not in _english() for y in x.split()):
            break
        run.append(x)
    if del_final:
        run = run[::-1]
    return '' if not run or len(run) > _WORD_LIMIT else ' '.join(run)


#: a citation of Cone's: `A I 49, 10`, `Ja VI 540, 4´`, `Thī 339`, or only `567, 21` after another
_CITATION = re.compile(r'(?:\b(?P<obra>[A-Z][a-zāīūṭḍṇḷṃñ]*(?:-[a-zṭ]+)?)\s+)?(?:(?P<vol>[IVX]+)\s+)?'
                   r'(?P<pag>\d+)(?P<lin>\s*,\s*\d+)?')
_NOT_WORK = {'Be', 'Ce', 'Ee', 'Se', 'Ke', 'Me', 'Ne'}


def _citations(text: str) -> list:
    """`[(end, 'work vol page')]` of the citations of a section, in order; a citation without a work
    (`; 567, 21`) inherits the work and volume of the previous one."""
    out, work, vol = [], None, None
    for m in _CITATION.finditer(text):
        o = m.group('obra')
        if o in _NOT_WORK:
            continue
        if o:
            work, vol = o, m.group('vol')
        elif not m.group('lin') or work is None:
            continue
        elif m.group('vol'):
            vol = m.group('vol')
        out.append((m.end(), ' '.join(x for x in (work, vol, m.group('pag')) if x)))
    return out


def _passages(text: str, citations: list, m) -> str:
    """The passage a «wr» note of Cone's speaks of (Jorge, 2026-11-01: "Cone gives an error
    for a specific passage. the same word may work fine elsewhere"): that
    of «in Ee at REF», or the citation preceding the parenthesis containing the note. `''` if it
    cites none («X is an occasional wr for Y»)."""
    t = m.group(0)
    at = re.search(r'\bat\s+(.*?)\s+is\s', t)
    if at:
        return ';'.join(c for _, c in _citations(at.group(1)))
    k = text.rfind('(', 0, m.start())
    if k < 0 or ')' in text[k:m.start()]:
        return ''
    before = [c for end, c in citations if end <= k and k - end <= 6]
    return before[-1] if before else ''


def _dop_errors(text: str, lemma, head) -> tuple:
    """`(text without the erroneous readings, [(erroneous, correct, prob, passages)])` of a section of the
    DOP. The erroneous and the correct, whole (`_abbreviated`); the correct is `''` where the DOP
    does not say it, and an erroneous one that cannot be rebuilt (`~` without a lemma, `…`) is not recorded.
    The text comes back with those readings blanked: they do not enter the lexicon as valid forms."""
    text = ' '.join(text.split())
    citations = _citations(text)
    out = []
    for rx, (g_wrong, g_prob, g_ok) in _ERRORS:
        chunks, last = [], 0
        for m in rx.finditer(text):
            wrong = _reading(m.group(g_wrong), lemma, head, del_final=True)
            is_ok = _reading(m.group(g_ok), lemma, head, del_final=False) if g_ok and m.group(g_ok) else ''
            if wrong and wrong not in _NOT_READING:
                out.append((wrong, is_ok, bool(m.group(g_prob)), _passages(text, citations, m)))
            # everything read is covered (site and siglum included, otherwise another rule picks them up again
            # a leer: «in Ee at Sp 589, 3 is wr for ghaṭite» daba `ee`), menos la correcta
            end = m.start(g_ok) if g_ok and m.group(g_ok) else m.end()
            chunks.append(text[last:m.start()] + ' ' * (end - m.start()))
            last = end
        text = ''.join(chunks) + text[last:]
    return text, out


def guarda(data: tuple, path: str = LEXICON) -> None:
    """Writes the lexicon and, at the end, the DOP's errata (lines `!errata`)."""
    lex, erratas = data
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as fh:
        fh.write('# ptslib: léxico de CPD, DOP y PED (lema o forma citada en el texto); derivado\n')
        for w in sorted(lex):
            fh.write(w + '\t' + ' '.join(f'{k}:{v}' for k, v in sorted(lex[w].items())) + '\n')
        fh.write('# erratas que señala el DOP: errónea, correcta (vacía si no la dice), wr o prob. wr, '
                 'artículo, pasajes citados (separados por «;»; vacío si no cita ninguno)\n')
        for wrong, is_ok, prob, art, passages in erratas:
            fh.write('\t'.join(('!errata', wrong, is_ok, PROB_WR if prob else WR, art, passages)) + '\n')
    os.replace(tmp, path)


_LEXICON = None
_BY_LENGTH = None
_ERRATAS = None


def lexicon() -> dict:
    global _LEXICON, _BY_LENGTH, _ERRATAS
    if _LEXICON is None:
        if not os.path.exists(LEXICON):
            guarda(construye())
        lex, erratas = {}, collections.defaultdict(list)
        with open(LEXICON, encoding='utf-8') as fh:
            for line in fh:
                if line.startswith('#'):
                    continue
                if line.startswith('!errata\t'):
                    _, wrong, is_ok, v, art, passages = line.rstrip('\n').split('\t')
                    for w in wrong.split():
                        erratas[w].append({'lectura': wrong, 'correcta': is_ok, 'veredicto': v,
                                           'articulo': art,
                                           'pasajes': [x for x in passages.split(';') if x]})
                    continue
                w, _, sources = line.rstrip('\n').partition('\t')
                lex[w] = dict(x.split(':', 1) for x in sources.split())
        _LEXICON, _ERRATAS = lex, dict(erratas)
        _BY_LENGTH = collections.defaultdict(list)
        for w in lex:
            _BY_LENGTH[len(w)].append(w)
    return _LEXICON


def dop_errata(word: str, passage: str | None = None) -> list:
    """Where the DOP says `palabra` is an erroneous reading: `[{lectura, correcta,
    veredicto, articulo, pasajes}]` (the reading may be of several words). With `pasaje`
    (`'A I 49'`, PTS work, volume and page as Cone cites them), only that passage's notes."""
    lexicon()
    es = _ERRATAS.get(normalize(word), [])
    if passage is None:
        return es
    p = ' '.join(passage.split())
    return [e for e in es if p in e['pasajes']]


def es_valida(word: str) -> bool:
    """`ptslib(palabra) == 'lectura válida'` without looking for the closest (cheap): it is in the
    lexicon and not only as a reading the DOP gives as erroneous."""
    lex = lexicon()
    w = normalize(word)
    return w in lex and not (set(lex[w]) == {'DOP'} and _ERRATAS.get(w))


def near(word: str, limit: int = 2, excluye: str | None = None):
    """`(lexicon word, distance)` closest at `limit` changes or fewer, or `None`.
    At equal distance, the one more dictionaries carry as a lemma."""
    from rapidfuzz.distance import Levenshtein
    from rapidfuzz import process
    lex = lexicon()
    w = normalize(word)
    best = None
    for length in range(len(w) - limit, len(w) + limit + 1):
        for candidate, d, _ in process.extract(w, _BY_LENGTH.get(length, ()), scorer=Levenshtein.distance,
                                          score_cutoff=limit, limit=None):
            if candidate == excluye:
                continue
            weight = sum(v == 'lema' for v in lex[candidate].values())
            if best is None or (d, -weight, candidate) < (best[1], -best[2], best[0]):
                best = (candidate, d, weight)
    return (best[0], best[1]) if best else None


def ptslib(word: str, detail: bool = False, passage: str | None = None):
    """`lectura válida`, `wr`, `prob. wr` or `lectura no encontrada` (see the module's
    docstring). With `detalle=True`, a dict with the verdict, the closest form of the lexicon,
    the distance and the dictionaries carrying it. With `pasaje` (`'A I 49'`), if Cone gives
    the word as erroneous **in that passage**, her verdict; in another, her note does not count."""
    lex = lexicon()
    w = normalize(word)
    dop = dop_errata(w)
    aqui = dop_errata(w, passage) if passage else []
    # only in the DOP, and only in its «wr» notes (`ghaṭīte` is a lemma to refer to the erratum):
    # it does not prove it is valid anywhere
    errata_only = dop and set(lex.get(w, {})) == {'DOP'}
    if aqui:
        dop = aqui
    if w in lex and not aqui and not errata_only:
        r = {'veredicto': VALID, 'forma': w, 'cercana': w, 'distancia': 0, 'fuentes': lex[w]}
    elif aqui:
        # Cone gives it as erroneous in this passage: her verdict, and the correct one if she says it
        v = WR if any(e['veredicto'] == WR for e in dop) else PROB_WR
        is_ok = next((e['correcta'] for e in dop if e['correcta']), None)
        r = {'veredicto': v, 'forma': w, 'cercana': is_ok, 'distancia': None, 'fuentes': {'DOP': 'errata'}}
    else:
        c = near(w, excluye=w if errata_only else None)
        if c is None:
            r = {'veredicto': NOT_FOUND, 'forma': w, 'cercana': None, 'distancia': None,
                 'fuentes': {}}
        else:
            candidate, d = c
            v = WR if d == 1 and len(w) >= 5 else PROB_WR if (d == 1 or len(w) >= 6) else NOT_FOUND
            r = {'veredicto': v, 'forma': w, 'cercana': candidate, 'distancia': d, 'fuentes': lex[candidate]}
    r['erratas_del_dop'] = dop
    return r if detail else r['veredicto']


#: works of the first four nikāyas, as Cone cites them (`D I 12`, `M III 1`, `S IV 289`, `A II 3`)
NIKAYAS_CONE = {'D': 'DN', 'M': 'MN', 'S': 'SN', 'A': 'AN'}
_ROMAN_NUMERAL = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6}


def _passage_order(p: str) -> tuple:
    t = p.split()
    vol = _ROMAN_NUMERAL.get(t[1], 0) if len(t) > 1 else 0
    pag = int(m.group(0)) if len(t) > 2 and (m := re.match(r'\d+', t[2])) else 0
    return vol, pag


class _All:
    def __contains__(self, _):
        return True


def _texts_with_notes() -> list:
    """The distinct DOP sections (the index points to the same chunk under many entries) that
    carry some «wr» note: `{articulo, lema, texto}`. `articulo` is the DOP entry as
    printed (`1agga`), `lemma` that of the note's section (the entry or the compound opening its
    subsection: `aggabīja`), `texto` plain and with normalised spaces, `trozos` the same
    text with its marks (`dop_volcado`)."""
    import gzip
    from foureditions.alignment import dop_dump
    path = os.path.join(DICTIONARIES, SOURCES[1][1])
    body = gzip.open(path + '.dict.dz').read()
    seen, out = set(), []
    for _, o, s in _index(path + '.idx'):
        if (o, s) in seen:
            continue
        seen.add((o, s))
        htm = body[o:o + s].decode('utf-8', 'replace')
        m = re.search(r'id="gd3form_lem" class="lemma">(.*?)</span>', htm)
        article = html.unescape(re.sub(r'<[^>]+>', '', m.group(1))).strip() if m else ''
        for lemma, head, chunk in _dop_sections(htm, _All()):
            t = ' '.join(_text(chunk).split())
            if re.search(r'\bwr\b', t):
                out.append({'articulo': article, 'lema': lemma or head, 'texto': t,
                            'trozos': dop_dump.trozos(chunk)})
    return out


def _enclosing_note(t: str, i: int) -> str:
    """Cone's note containing position `i`: the parenthesis enclosing it (with its citation
    and the editions reading as the text: «(… ~esu ca, Be, Ce so; Ee wr uppattitesu)»), or, if
    there is none, the sentence between `;` or `—` («X in Ee at S III 153, 19 is wr for Y (Be, Ce, Se so)»)."""
    prof, k = 0, i
    while k > 0 and i - k < 500:
        c = t[k - 1]
        if c == ')':
            prof += 1
        elif c == '(':
            if prof == 0:
                prof = 0
                for j in range(k - 1, min(len(t), k + 900)):
                    if t[j] == '(':
                        prof += 1
                    elif t[j] == ')':
                        prof -= 1
                        if prof == 0:
                            return t[k - 1:j + 1]
                break
            prof -= 1
        k -= 1
    a = max(t.rfind(';', 0, i), t.rfind('—', 0, i)) + 1
    b = min([x for x in (t.find(';', i), t.find('—', i)) if x >= 0] or [len(t)])
    return t[a:b].strip()


def erratum_notes(texts: list, reading: str, passages: list) -> list:
    """The DOP notes (textual) where that erratum appears: those carrying the last word of the
    reading next to a `wr` and the page of one of its passages. It is the dictionary's reading as
    is: the correct one, where Cone gives it otherwise than «for Y», is in the note (the quoted text
    with `~` for the lemma, and which editions read it so: «Be, Ce, Se so»)."""
    w = reading.split()[-1]
    pag = [m.group(0) for p in passages if (m := re.search(r'\d+$', p))]
    out, vistas = [], set()
    for sec in texts:
        t = sec['texto']
        for m in re.finditer(re.escape(w), t):
            context = t[max(0, m.start() - 250):m.end() + 120]
            if not re.search(r'\bwr\b', context):
                continue
            note = _enclosing_note(t, m.start())
            if re.search(r'\bwr\b', note) and any(x in context or x in note for x in pag) \
                    and (sec['articulo'], note) not in vistas:
                vistas.add((sec['articulo'], note))
                out.append({'articulo': sec['articulo'], 'lema': sec['lema'], 'nota': note})
    return out


def erratas_json(path: str) -> dict:
    """Writes to `path` the list of readings the DOP gives as erroneous (`wr`) or probably
    erroneous (`prob. wr`), one per distinct erratum (reading, correct, verdict and passages). It does not carry
    the article: the DOP's index gives the same erratum under dozens of entries (that of `aggabhījaṃ`,
    under 58) and none is reliable as the note's place. First those citing DN, MN, SN or AN (Jorge, 2026-11-05: "first,
    the first four nikāyas"), by nikāya, volume and page; then the rest. The correct one is
    `null` where Cone does not give it with «for Y» and `pasajes` stays empty where she cites none. `notes` carries, of each DOP note, its entry, its subentry (lemma) and the text as is (Jorge, 2026-11-05: "many times it carries the correct reading, but one has to read
    the dictionary well"): there is the reading of the other editions, which Cone writes as the quoted
    text with `~` for the lemma and «Be, Ce, Se so». It is not interpreted."""
    import json
    lexicon()
    unicas = {}
    for lista in _ERRATAS.values():
        for e in lista:
            k = (e['lectura'], e['correcta'], e['veredicto'], tuple(e['pasajes']))
            unicas.setdefault(k, set()).add(e['articulo'])
    rows = []
    for (wrong, is_ok, v, passages), arts in unicas.items():
        nik = sorted({NIKAYAS_CONE[p.split()[0]] for p in passages if p.split()[0] in NIKAYAS_CONE},
                     key=list(NIKAYAS_CONE.values()).index)
        rows.append({'lectura': wrong, 'correcta': is_ok or None, 'veredicto': v,
                      'pasajes': list(passages), 'nikayas': nik})
    texts = _texts_with_notes()
    for f in rows:         # only those of the four nikāyas: finding each one's note is slow
        f['notas'] = erratum_notes(texts, f['lectura'], f['pasajes']) if f['nikayas'] else None
    order = list(NIKAYAS_CONE.values())

    def key(f):
        if not f['nikayas']:
            return (1, 0, (0, 0), f['lectura'])
        pas = [p for p in f['pasajes'] if NIKAYAS_CONE.get(p.split()[0]) == f['nikayas'][0]]
        return (0, order.index(f['nikayas'][0]), min(map(_passage_order, pas)), f['lectura'])
    rows.sort(key=key)
    out = {'fuente': 'A Dictionary of Pāli (Margaret Cone), notas «wr» y «prob. wr»; extraídas por ptslib',
           'total': len(rows), 'en_cuatro_nikayas': sum(bool(f['nikayas']) for f in rows),
           'erratas': rows}
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    four = [f for f in rows if f['nikayas']]
    with open(path.replace('.json', '-4-nikayas.json'), 'w', encoding='utf-8') as fh:
        json.dump({'fuente': out['fuente'], 'alcance': 'solo las que citan DN, MN, SN o AN',
                   'total': len(four), 'erratas': four}, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    return out


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    if '--erratas-json' in argv:
        k = argv.index('--erratas-json')
        r = erratas_json(argv[k + 1])
        print(f"{r['total']} erratas, {r['en_cuatro_nikayas']} citan DN, MN, SN o AN")
        return
    if '--construir' in argv:
        lex, erratas = construye()
        guarda((lex, erratas))
        n = collections.Counter(k for v in lex.values() for k in v)
        lemmas = sum(any(x == 'lema' for x in v.values()) for v in lex.values())
        distinct = {(m, b, p) for m, b, p, _, _ in erratas}
        con_pasaje = sum(bool(x) for *_, x in erratas)
        print(f'{len(lex)} formas ({lemmas} lemas de algún diccionario); por diccionario: {dict(n)}')
        print(f'{len(distinct)} erratas del DOP ({sum(not p for _, _, p in distinct)} wr, '
              f'{sum(p for _, _, p in distinct)} prob. wr; {sum(bool(b) for _, b, _ in distinct)} con la correcta); '
              f'de {len(erratas)} notas, {con_pasaje} citan su pasaje')
        argv = [a for a in argv if a != '--construir']
    for p in argv:
        r = ptslib(p, detail=True)
        extra = f" → {r['cercana']} (a {r['distancia']}; {' '.join(sorted(r['fuentes']))})" \
            if r['cercana'] and r['distancia'] else ''
        if r['fuentes'] == {'DOP': 'errata'}:
            extra = f" (el DOP: {r['erratas_del_dop'][0]['lectura']} es {r['veredicto']}" + \
                (f" for {r['cercana']})" if r['cercana'] else ', sin decir la correcta)')
        print(f"{p}: {r['veredicto']}{extra}")


if __name__ == '__main__':
    main()
