# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""A reading is written as its edition prints it (Jorge, 2026-12-28: «la lectura que está establecida
como variante, debe encontrarse perfectamente en su fuente», «la forma cruda (raw) parece que no se
está respetando»).

The collation compares words brought to one notation: `katam’ assa` as `katamassa`, `saṃkilesikā` as
`saṅkilesikā`, a passage without its `…pe…`. That form decides what is a variant, and it was also the
one written. Here, in the finished XML, the reading takes the edition's own form, from the words at its
address (`raw`): its division, its letters, its apostrophes and its marks of abbreviation. The form compared stays in
`compared`, for the steps that sort the readings by kind.

A mark of abbreviation is written as the edition prints it, and where it prints it: `-pe-`, `--pe--`,
`.pe.`, `. . . pe . . .`, `viharati… tatra` (Jorge, 2026-12-28, of `…pe…` written for «…»: «eso es no respetar el texto
crudo»). Of the edition's text only this is left out: capitals, sentence punctuation, quotation marks,
brackets and the digits of the note calls. «ṁ» is written «ṃ», and the Cambodian «nṭ» is read «nt»
(Jorge, 2026-11-20).

A reading whose words are not in the edition's pages is not reliable any more, and leaves the new style.
The functions of this module only work on text; `word_place` finds the words and calls them."""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.raw_form')

import functools
import re

PE = '…pe…'
_MARKS = ('pe', 'pa', 'la', 'gha', 'peyyālaṃ', 'peyyālo')
#: a mark in a form, while the form is worked on: it is between these two, which `plain` takes away
_OPEN, _SHUT = '\ue000', '\ue001'
#: a blank inside a mark (`. pe .`), so that it stays one token
_BLANK = '\ue002'
_MARK = re.compile(f'{_OPEN}[^{_SHUT}]*{_SHUT}')
_DOTS = r'\.(?:\s?\.)*'
_MARK_IN = re.compile(rf'(?:…|\.{{2,}}|--|(?<!\S)-|(?<!\S){_DOTS})\s?(?:pe|pa|la)\s?(?:…|--|-(?!\w)|{_DOTS})'
                      rf'|…|\.{{3,}}|(?<!\S)\.(?:\s\.)+', re.I)
_ALONE = re.compile(r'(?<!\S)pe(?!\S)')
_BROKEN = re.compile(r'(?<=[^\W\d_])-\s+(?=<?[^\W\d_])')
_BETWEEN = re.compile(r'[(),;:?!/|]|(?<!…)\.(?!\s*pe\b)')
_VELAR = re.compile(r'ṅ(?=[kg])')
#: the PTS's vowel of two words run together: written as printed, compared as the long one or the plain
_JOINED = str.maketrans('âîûêô', 'āīūeo')
_NASAL = str.maketrans('ṅñṇnm', 'ṃṃṃṃṃ')
_QUOTES = '’‘\'´`ʼ'
_VOWELS = 'aāiīuūeoṃâîûêô'


def plain(form: str) -> str:
    """The form as it is written."""
    return form.replace(_OPEN, '').replace(_SHUT, '')


@functools.lru_cache(maxsize=1 << 17)
def letters(text: str) -> str:
    """The letters alone, without the marks: what two forms of one reading share."""
    text = _ALONE.sub(' ', _MARK_IN.sub(' ', _MARK.sub(' ', text.lower().replace('ṁ', 'ṃ').translate(_JOINED))))
    return _VELAR.sub('ṃ', ''.join(c for c in text if c.isalpha()))


@functools.lru_cache(maxsize=1 << 17)
def nasals_aside(text: str) -> str:
    """`letters` with every nasal alike: `āyasmantañca` where the edition prints `āyasmantaṃ ca`. It only
    finds the place; what is written is what the edition prints there."""
    return letters(text).translate(_NASAL)


def _word(token: str, sig: str) -> str:
    """A printed word without what is not of it."""
    out = [c for c in token if c.isalpha() or c in _QUOTES or c == '-']
    while out and (out[-1] == '-' or out[-1] in _QUOTES and not (
            sig == 'Ee' and len(out) > 1 and out[-1] != '‘' and out[-2].isalpha() and out[-2] not in _VOWELS)):
        out.pop()                              # a closing quote; not the elision of `ten’`
    while out and (out[0] == '-' or out[0] in _QUOTES and not (sig == 'Ee' and out[0] not in '‘`')):
        out.pop(0)                             # an opening quote; not the elision of `’haṃ`
    return ''.join('’' if c in _QUOTES else c for c in out)


def printed(raw: str, sig: str) -> str:
    """The form to write, from the edition's text `raw`, with its marks set off (`plain`)."""
    text = raw.lower().replace('ṁ', 'ṃ')
    if sig == 'Ke':
        text = text.replace('nṭ', 'nt')
    if sig == 'Ee':
        text = _BROKEN.sub('', text)          # a word broken at the end of a page
    text = _MARK_IN.sub(lambda m: f'{_OPEN}{m.group(0)}{_SHUT}', text)
    parts, last = [], 0
    for m in _MARK.finditer(text):
        parts += [_BETWEEN.sub(' ', text[last:m.start()]), m.group(0).replace(' ', _BLANK)]
        last = m.end()
    text = ''.join(parts) + _BETWEEN.sub(' ', text[last:])
    out = []
    for token in text.split():
        bare = ''.join(c for c in token if c.isalpha())
        if _OPEN not in token and bare in _MARKS and (bare == 'pe' or token != bare or sig == 'Ee'):
            if not (token != bare and out and out[-1].endswith(_SHUT)):      # not the «[pe]» that explains «pa»
                out.append(f'{_OPEN}{bare}{_SHUT}')
            continue
        w, at = '', 0
        for m in _MARK.finditer(token):       # a mark may be joined to its word: `viharati…`
            w += _word(token[at:m.start()], sig) + m.group(0)
            at = m.end()
        w += _word(token[at:], sig)
        if any(c.isalpha() for c in w) or _OPEN in w:
            out.append(w)
    form = ' '.join(out).replace(_BLANK, ' ')
    return re.sub(f'^(?:{_MARK.pattern}|\\s)+|(?:{_MARK.pattern}|\\s)+$', '', form)


_RUN = re.compile(r'[^\W\d_]+')
_JOINS = _QUOTES + '-'


def runs(token: str, sig: str) -> list:
    """`[(letters, is it a mark)]` of each run of letters in a word of the edition's text. A mark stands alone:
    `-pe-`, `viharati…pe…`; not the «pe» of `pe’tāni` nor, in Eᵉ, the «pa» of `ti-pa-duve`."""
    text = token.lower().replace('ṁ', 'ṃ').translate(_JOINED)
    if sig == 'Ke':
        text = text.replace('nṭ', 'nt')
    out = []
    if re.fullmatch(r'\W*(?:pe|pa|la)-(?:pe|pa|la)\W*', text):          # `la-pe`
        return [(w, True) for w in _RUN.findall(text)]
    for m in _RUN.finditer(text):
        a, b = m.span()
        mark = m.group(0) in _MARKS
        if mark:
            before = a > 1 and text[a - 1] in _JOINS and text[a - 2].isalpha()
            after = b + 1 < len(text) and text[b] in _JOINS and text[b + 1].isalpha()
            both = before and after and sig != 'Ee' and text[a - 1] == text[b] == '-'       # `anantara-pe-diṭṭhi`
            mark = both or not before and not after
        out.append((m.group(0).replace('ṅ', 'ṃ'), mark))      # `saṅ-` at the end of a line, `khaṃ` on the next
    return out


def _spots(form: str) -> list:
    """Where each letter of `form` is, the marks aside."""
    out, inside = [], False
    for i, c in enumerate(form):
        if c == _OPEN or c == _SHUT:
            inside = c == _OPEN
        elif not inside and c.isalpha():
            out.append(i)
    return out


def piece(form: str, shown: str):
    """The part of `form` that a note shows as `shown`: whole, cut (`-ṅka-`), or its end («inserts
    …»); None if it is not one place."""
    part, whole = letters(shown), letters(form)
    if part and part not in whole:
        part, whole = nasals_aside(shown), nasals_aside(form)
    if not part or part not in whole:
        return None
    if part == whole:
        return form
    # a hyphen says that the word is cut (`-ṅka-`), but not that of a mark: `-pe- tena`, of a note already written
    marks = [m.span() for m in _MARK_IN.finditer(shown)]
    head = shown.lstrip().startswith('-') and not any(not shown[:a].strip() for a, _ in marks)
    tail = shown.rstrip().endswith('-') and not any(not shown[b:].strip() for _, b in marks)
    if head and tail:
        if whole.count(part) != 1:
            return None
        k = whole.index(part)
    elif tail:
        k = 0 if whole.startswith(part) else -1
    else:
        k = len(whole) - len(part) if whole.endswith(part) else -1
    if k < 0:
        return None
    spots = _spots(form)
    a, b = spots[k], spots[k + len(part) - 1] + 1
    while b < len(form) and form[b] == '’':
        b += 1
    if a and form[a - 1] == '’' and (a == 1 or form[a - 2] == ' '):
        a -= 1
    out = form[a:b]
    if _MARK_IN.match(shown.lstrip()) or _ALONE.match(shown.lstrip()):
        before = re.search(f'{_MARK.pattern}\\s?$', form[:a])      # «inserts …pe… ayaṃ»: the mark is of it
        out = (before.group(0) if before else f'{PE} ') + out
    return ('-' if head else '') + out + ('-' if tail else '')


_CLAUSE = re.compile(r'((?:[CESKM]ᵉ )+)(.*)$', re.S)
_VERB = re.compile(r'(inserts? )(.*)$', re.S)
_TAIL = re.compile(r'( throughout\b.*)$', re.S)
SHOWN = {'Cᵉ': 'Ce', 'Eᵉ': 'Ee', 'Sᵉ': 'Se', 'Kᵉ': 'Ke', 'Mᵉ': 'Ms'}
_SILENT = ('absent', 'omits', 'omit', 'abbreviates', 'abbreviate', PE)


def rewrite(text: str, forms: dict, out: set, told) -> str:
    """The cited part of a note's visible `text`, each edition's reading in its own form. `forms`:
    edition → its forms; `out`: the editions whose reading is not reliable any more."""
    head, mark, body = text.rpartition('] ')
    clauses = []
    for clause in body.split('; ') if body else ():
        m = _CLAUSE.match(clause)
        if not m:
            clauses.append(clause)
            continue
        what = m.group(2)
        tail = _TAIL.search(what)
        shown = what[:tail.start()] if tail else what
        verb = _VERB.match(shown)
        shown = verb.group(2) if verb else shown
        groups = {}
        for s in m.group(1).split():
            e = SHOWN[s]
            silent = shown.startswith(_SILENT) and shown in _SILENT or shown.startswith('in full')
            if e in out and not silent:
                continue
            new = shown
            if not silent:
                for form in forms.get(e, ()):
                    got = piece(form, shown)
                    if got:
                        new = plain(got)
                        break
                else:
                    if e in forms:
                        told['texto visible que no se pudo cambiar'] += 1
            groups.setdefault(new, []).append(s)
        for new, sigla in groups.items():
            v = '' if not verb else 'inserts ' if len(sigla) == 1 else 'insert '
            clauses.append(' '.join(sigla) + ' ' + v + new + (tail.group(1) if tail else ''))
    return head + mark + '; '.join(clauses) if clauses else ''


def shown(text: str) -> dict:
    """Edition → what a note's visible `text` shows of its reading."""
    out = {}
    for clause in text.rpartition('] ')[2].split('; '):
        m = _CLAUSE.match(clause)
        if m:
            what = _TAIL.sub('', _VERB.sub(r'\2', m.group(2)))
            for s in m.group(1).split():
                out.setdefault(SHOWN[s], what)
    return out
