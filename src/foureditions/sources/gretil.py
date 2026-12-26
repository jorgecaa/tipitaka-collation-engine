#!/usr/bin/env python3
# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""gretil — the PTS read from GRETIL's files (phase 1 of `PLAN-gretil.md`).

    python3 gretil.py "DN I" 9          # one page: header, text and notes
    python3 gretil.py --compara         # against today's base, page by page

Why it exists (Jorge, 2026-10-11): the PTS database has licence
problems; GRETIL's files are the same digital input (Dhammakaya
Foundation, 1989-1996) with an open licence —CC BY-SA 4.0, © Pali Text Society and
Dhammakaya Foundation, 2015—. **This module does not replace anything yet**: it lives
behind `pts.py`, which keeps reading the base until phase 3.

It delivers each page **in the conventions the base has today**, so that what
`pts.py` and `pali_norm` do afterwards serves unchanged:

- the note call, which GRETIL marks apart, goes as a digit glued to the word;
- `||` is `║`;
- the marker GRETIL adds to the Saṃyutta's titles (`SN_1.1,4.6.`) is removed.

And three things **GRETIL does not tell apart and are rebuilt here by rule** —they
are not certain, and `--compara` says how often they are right—:

- the apostrophe: GRETIL writes the elision (`c' eva`) and the closing quote
  (`santan’ ti`) the same (`';`). It is elision if it follows a consonant and the next
  word starts with a vowel; otherwise, a quote;
- the abbreviation sign `º`: GRETIL writes it with a hyphen. It is recovered where
  the hyphen cannot be a compound's (followed by a blank, at the start of a
  word, loose, or at the end of the line before a bracket); **at the end of the
  line before a word it cannot be told from the line-break hyphen and is lost**.
  In the five volumes of the Saṃyutta it is delivered as `°`;
- nothing more: the hyphen the Saṃyutta I prints before `ti` (`aggan-ti`) GRETIL
  gives as a space, and so it stays.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.sources.gretil')

import cython                     # its records are C types when compiled (`cython.cclass`)
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import functools
from foureditions.alignment import elementary
import html
import os
import re
import sys
import unicodedata
from dataclasses import dataclass

RAIZ = workspace_root()
FOLDER = project_path('gretil', 'Pali Text Society Edition (Ee)', '2_sut')

#: volume → file (the annotated version, `…ou.htm`: text in the layout
#: of the book and footnotes). The four nikāyas and, from the Khuddaka, the Sutta
#: Nipāta, the Dhammapada and the Theragāthā/Therīgāthā (Jorge's decisions).
FILES = {
    'DN I': '1_digh/dighn1ou', 'DN II': '1_digh/dighn2ou', 'DN III': '1_digh/dighn3ou',
    'MN I': '2_majjh/majjn1ou', 'MN II': '2_majjh/majjn2ou', 'MN III': '2_majjh/majjn3ou',
    'SN I': '3_samyu/samyu1ou', 'SN II': '3_samyu/samyu2ou', 'SN III': '3_samyu/samyu3ou',
    'SN IV': '3_samyu/samyu4ou', 'SN V': '3_samyu/samyu5ou',
    'AN I': '4_angu/angut1ou', 'AN II': '4_angu/angut2ou', 'AN III': '4_angu/angut3ou',
    'AN IV': '4_angu/angut4ou', 'AN V': '4_angu/angut5ou',
    # from the Khuddaka, only the Sutta Nipāta, and in the version corrected by Jorge
    # (2026-10-16, github.com/jorgecaa/suttanipata-corrected); GRETIL's as
    # it came is in `.trash/gretil-sutnipou-2026-10-16/`
    'Sn': '5_khudd/sutnipou',
    # the Theragāthā and the Therīgāthā, which in the PTS are a single volume (pp. 1–115 and
    # 123–174) and in GRETIL two files (Jorge, 2026-10-16: "correct gretil's whole
    # Theragatha… both")
    'Th & Th': '5_khudd/theragou+5_khudd/therigou',
    # the Dhammapada of Hinüber–Norman (1995), to correct it whole in the
    # review tool (Jorge, 2026-10-21); not yet collated
    'Dhp': '5_khudd/dhampdou',
    # the rest of the Khuddaka GRETIL carries (Jorge, 2026-10-23: "enable the review for the
    # remaining books of Khuddaka Nikāya of GRETIL"), only to review by hand against the
    # scan: none is collated. The names are those of `pts._BOOKS`.
    'Khp': '5_khudd/khudp_ou', 'Ud': '5_khudd/udana_ou', 'It': '5_khudd/itivutou',
    'Vv': '5_khudd/vimvatou', 'Pv': '5_khudd/petvatou',
    'Ja I': '5_khudd/jatak1ou', 'Ja II': '5_khudd/jatak2ou', 'Ja III': '5_khudd/jatak3ou',
    'Ja IV': '5_khudd/jatak4ou', 'Ja V': '5_khudd/jatak5ou', 'Ja VI': '5_khudd/jatak6ou',
    'Nidd I': '5_khudd/nidde1ou', 'Nidd II': '5_khudd/nidde2ou',
    'Patis I': '5_khudd/patis1ou', 'Patis II': '5_khudd/patis2ou',
    'Ap': '5_khudd/apadanou', 'Bv': '5_khudd/budvmsou', 'Cp': '5_khudd/carpitou',
    # the Milindapañha (Trenckner, PTS 1890), from GRETIL's folder `2_parcan` (2026-10-25,
    # Jorge: "if vri works are missing, it is because not all have been downloaded"): only to check
    # the page marks of the reference table; GRETIL's Nettippakaraṇa and Peṭakopadesa
    # are the Sinhalese edition (SLTP), not the PTS's, and are not downloaded.
    'Mil': '../2_parcan/milindou',
    # Oldenberg's Vinaya (PTS, 1879–1883), from GRETIL's folder `1_vin` (Jorge, 2026-10-31:
    # "yes" to connecting it): I Mahāvagga, II Cullavagga, III–IV Suttavibhaṅga, V Parivāra. The
    # footnotes of I and II are not in GRETIL (0 pages with apparatus; III 170, IV 198, V 54).
    'Vin I': '../1_vin/vin1maou', 'Vin II': '../1_vin/vin2cuou', 'Vin III': '../1_vin/vin3s1ou',
    'Vin IV': '../1_vin/vin4s2ou', 'Vin V': '../1_vin/vin5paou',
    # the PTS's Abhidhamma, from GRETIL's folder `3_abh` (2026-11-01, autonomous task: "the
    # same work… with the Abhidhamma"). The names are those of `pts._BOOKS`. Of the Tika-paṭṭhāna
    # (Rhys Davids, 1921–23, with Buddhaghosa's commentary) GRETIL carries only pp. 1–7, 69–229 and
    # 317–344.
    'Dhs': '../3_abh/dhamsgou', 'Vibh': '../3_abh/vibhanou', 'Dhātuk': '../3_abh/dhatukou',
    'Pp': '../3_abh/pugpan_ou', 'Kv': '../3_abh/kathavou',
    'Yam I': '../3_abh/yamak_1ou', 'Yam II': '../3_abh/yamak_2ou', 'Dukap': '../3_abh/patdukou',
    'Tikap I': '../3_abh/patti1ou', 'Tikap II': '../3_abh/patti2ou',
    'Tikap III': '../3_abh/patti3ou',
}


#: Volumes GRETIL lacks that are read from the transcriptions reviewed by Jorge
#: (`transcripciones.py`): Hardy's Nettippakaraṇa (PTS, 1902). Only the pages
#: he has reviewed count; `transcripciones.state` says how many they are.
TRANSCRIBED = ('Nett', 'Peṭ')


def hay(volume: str) -> bool:
    """Is this volume read, from a GRETIL file or from a reviewed transcription?"""
    return volume in FILES or volume in TRANSCRIBED


def rutas(volume: str) -> list:
    """The GRETIL files of a volume (`Th & Th` is two)."""
    return [os.path.join(FOLDER, a + '.htm') for a in FILES[volume].split('+')]

ATTRIBUTION = ('Pali Text Society y Dhammakaya Foundation, 2015; entrada digital de '
              'la Dhammakaya Foundation (1989-1996), versión de GRETIL; '
              'CC BY-SA 4.0')


@cython.cclass
@dataclass(frozen=True)
class Page:
    numero: int
    encabezado: str         # the page's running head (in italics in GRETIL)
    texto: str              # the body, in the conventions of the base
    aparato: str            # the footnotes, as GRETIL carries them


#: On two pages (DN II 282, SN II 129) GRETIL's conversion took all digits
#: for note calls, also that of the page mark. On one (Ap 9) blanks come before the mark, and the page
#: was read as the end of the one before, with its running head (2026-12-25).
_PAGE = re.compile(r'<b>\s*\[page (?:<span class="red"><sup>)?(\d+)'
                     r'(?:</sup></span>)?\]</b><BR>\n')
_NOTES = re.compile(r'<span class="red">-{10,}<BR>\n?(.*?)</span>(?:<BR>)?\n?', re.S)
_HEAD = re.compile(r'<i>(.*?)</i><BR>\n', re.S)
_CALL = re.compile(r'<span class="red"><sup>(.*?)</sup></span>')
# the verse reference GRETIL puts in the text: `SN_1.2` in the Saṃyutta, in
# the Sutta Nipāta `Sn_I,1.1` (vagga in Roman numerals; 2026-10-16: it slipped in as «sn_i»)
# and in the Dhammapada `Dhp_1` (2026-10-21: it slipped in as «dhp»); in the Vimānavatthu
# `Vv_I,1[=1].1` (2026-10-26: it arrived as «vv_i,1 .1»); in the Apadāna `ApTha_1,6.36`,
# `ApThi_…`, `ApBud_1`, `ApPac_1` (2026-10-26); in the Dhātukathā `Dhātuk_I.1`, `Dhātuk_I .1`,
# `Dhātuk_ .1`, `Dhātuk_I.1-3` (2026-11-01)
_SN_MARKER = re.compile(r'SN_[0-9.,()]+\s?|Sn_[IVX]+,[0-9.]+\s?'
                          r'|Thī?_\*?[0-9.,]+\s?|Dhp_[0-9.,()-]+\s?'
                          r'|Vv_[IVX]+,[0-9]+\[=[0-9]+\]\.[0-9-]+\s?'
                          r'|Ap(?:Tha|Thi|Bud|Pac)_[0-9.,]+\s?'
                          r'|Nidd_I\.[0-9]+:[0-9]+\s?'
                          r'|Cp_[IVX]+,[0-9.]+\s?|Bv_[0-9]+\.[0-9]+\s?'
                          r'|Paṭis_[IVX]+,[IVX]+\.[0-9.]+:\s?'
                          r'|Dhātuk_[IVX]* ?\.[0-9]+(?:[,-][0-9]+)?\s?')
#: the same, over a page with its calls marked: GRETIL sometimes marks a digit of the reference
#: as a call (`SN_2,1.3<sup>5</sup>`); in the plain text those digits are the reference's and go
#: with it, so here the marks may stand where its digits do
_SN_MARKER_MARKED = re.compile(_SN_MARKER.pattern.replace('[0-9', '[\ue010\ue0110-9'))
_AS_IN = re.compile(r'\b(?:As in|The same as) No\. \d+(?:,[0-9-]+)?')
_LABEL = re.compile(r'<[^>]+>')
_LETTER = r'[^\W\d_]'
_VOWEL = 'aāiīuūeoAĀIĪUŪEO'
_ELISION = re.compile(r"(?<=[^\W\d_" + _VOWEL + r"ṃ])';(?=[ \t]*\n?[ \t]*-?[" + _VOWEL + '])')
_CONTROL = re.compile(r'[\x00-\x08\x0b-\x1f\x7f]')
_DASH = re.compile(r'^_{5,}\s*$', re.M)
_ABBREVIATE = (
    (re.compile(r'(?<=' + _LETTER + r')-(?=[ \t]+(?!--)\S)'), 'º'),        # viveka- virāga-
    (re.compile(r'(?<![^\s])-(?=' + _LETTER + ')'), 'º'),                   # -nāparam
    (re.compile(r'(?m)^([ \t]*)-(?=[ \t]+' + _LETTER + ')'), r'\1º'),      # - Phasso
    (re.compile(r'(?<=' + _LETTER + r')-(?=[ \t]*\n[ \t]*[\[º(])'), 'º'),  # viveka-\n[pe]
)


def _require_nfc(text: str, origin: str) -> str:
    """The text, if it is in NFC; if not, an error saying where.

    Everything entering today is (GRETIL's files, the reviewed sheets, the
    OCR readings, the corrections) and no later step normalises Unicode:
    an `ā` written as `a` + combining macron would reach the collation split in two
    (the combining mark is not a word character) without a signal. It warns, it does not
    convert silently: a decomposed text is a datum that has to be seen
    (`PLAN-caracteres-gretil.md`, phase 2)."""
    if unicodedata.normalize('NFC', text) != text:
        # the first combining mark is where the decomposed letter is seen
        malo = next((i for i, c in enumerate(text) if unicodedata.category(c) == 'Mn'), 0)
        near = text[max(0, malo - 15):malo + 15]
        raise ValueError(f'{origin}: texto que no está en NFC (cerca de {near!r}); '
                         f'una letra descompuesta se partiría en dos al cotejar')
    return text


def _plain(t: str) -> str:
    return html.unescape(_LABEL.sub('', t.replace('<BR>\n', '\n').replace('<BR>', '\n')))


#: A note call kept in its place, between these two private-use characters, while the page is
#: corrected (`clean_page`): GRETIL marks every call (`<sup>`), and knowing where they stand lets
#: the preprocessing (`pts_clean`) take them out exactly, instead of by the rule of `pts.clean`
#: (digits glued after a letter), which leaves those after a sign (`ca.1`, `viditā,2`) and breaks
#: a compound whose hyphen carries one (`Pisuṇā-3 vācaṃ`) (Jorge, 2026-11-23: «el módulo debe
#: omitir el aparato crítico completo y sus notas respectivas»).
CALL_OPEN, CALL_CLOSE = '\ue010', '\ue011'
_CALL_LETTER = re.compile(r'[^\W\d_]')
_MARKED_CALL = re.compile('\ue010([^\ue011]*)\ue011')
#: the `º` rules, with a marked call between the hyphen and what follows it taken as absent: in the
#: plain text its digits keep the hyphen from being read (`sati-1 ║ samādhi°`, SN V 230, where the
#: scan prints `sati°¹ | samādhi°`), and once the call is out the hyphen would join the next word
_ABBREVIATE_MARKED = tuple((re.compile(p.pattern.replace(
    ')-(?=', ')-(?=(?:\ue010[^\ue011]*\ue011)?'), p.flags), r) for p, r in _ABBREVIATE)


def without_marks(text: str) -> str:
    """The text with each marked call written as GRETIL's plain text carries it (its digits)."""
    return _MARKED_CALL.sub(r'\1', text) if CALL_OPEN in text else text


def cuerpo(chunk: str, abrevia: bool = True, mark_calls: bool = False) -> str:
    """The body of a GRETIL page, in the conventions of the base.

    `abrevia=False`, for what is transcribed in this format: the rule rebuilding the `º`
    GRETIL wrote as a hyphen belongs to GRETIL's files; a transcription
    carries the hyphen the book prints (`-pe-`) (Jorge, 2026-11-10).
    `mark_calls`: each note call between `CALL_OPEN` and `CALL_CLOSE` instead of its bare digits."""
    c = _CALL.sub(CALL_OPEN + r'\1' + CALL_CLOSE if mark_calls else r'\1', chunk)
    c = (_SN_MARKER_MARKED if mark_calls else _SN_MARKER).sub('', c)
    # the Vimānavatthu does not reprint repeated verses and leaves in their place an
    # editor's indication in English, `As in No. 54` / `The same as No. 54,7-8` (Vv 55–59): it is an
    # abbreviation, and is written with the PTS's mark, a row of dots (Jorge,
    # 2026-10-26: "read it as an abbreviation"), so that it is not read as an omission
    c = _AS_IN.sub('. . .', c)
    c = _plain(c).replace('||', '║')
    c = _ELISION.sub("'", c).replace("';", '’')
    c = _DASH.sub('', c)
    # `ḥ` is not a Pāli letter nor is it in the book: it is a residue of GRETIL's
    # conversion. At the end of the line (55 times, nearly all closing a page
    # of the Saṃyutta I) it replaces nothing and is removed; inside a word
    # (eight times) it is in the place of a lost letter and is left visible.
    c = re.sub(r'ḥ(?=[ \t]*(?:\n|$))', '', c)
    # the hyphen opening a word after an apostrophe (`Sir' -avhāyanaṃ`) is that of
    # the elision, not an abbreviation: it is kept before searching for the `º`
    c = re.sub(r"(['’]\s+)-(?=" + _LETTER + ')', '\\1\x00', c)
    if abrevia:
        for patron, por in (_ABBREVIATE_MARKED if mark_calls else _ABBREVIATE):
            c = patron.sub(por, c)
    c = c.replace('\x00', '-')
    # a control character that is neither a line break nor a tab is not text of the book: the
    # Sutta Nipāta carries a `\x07` (bell) before the folio mark `[F._28]`
    # (PLAN-caracteres-gretil.md, phase 3)
    return _CONTROL.sub('', c)


def part(fuente: str, abrevia: bool = True, mark_calls: bool = False) -> dict:
    """`{page number: Pagina}` of a whole GRETIL file (`mark_calls`: see `cuerpo`)."""
    z = _PAGE.split(fuente)
    out = {}
    for i in range(1, len(z), 2):
        c = z[i + 1]
        if mark_calls:                # what is stripped for the collation (`pts_strip`)
            from foureditions.sources import pts_strip
            c = pts_strip.canonical(c)
        notes = '\n'.join(_plain(n).strip('\n') for n in _NOTES.findall(c))
        c = _NOTES.sub('', c)
        m = _HEAD.match(c)
        head = _plain(m.group(1)).strip() if m else ''
        if m:
            c = c[m.end():]
        if mark_calls:
            c = pts_strip.heads_inside(c)[0]
        out[int(z[i])] = Page(int(z[i]), head, cuerpo(c, abrevia, mark_calls), notes)
    return out


@functools.lru_cache(maxsize=None)
def paginas(volume: str) -> dict:
    """The pages as they are in the GRETIL file."""
    return _pages(volume, False)


@functools.lru_cache(maxsize=None)
def marked_pages(volume: str) -> dict:
    """The pages as they are in the GRETIL file, with their note calls marked (`cuerpo`)."""
    return _pages(volume, True)


def _pages(volume: str, mark_calls: bool) -> dict:
    out = {}
    for path in rutas(volume):
        # GRETIL's files carry Windows line endings (CRLF): `newline=None`
        # (what Python does by default, said here) turns them into `\n`, which is what
        # all the patterns above expect
        with open(path, encoding='utf-8', newline=None) as fh:
            # the Khuddakapāṭha carries `<br>` in lower case; the others, `<BR>`
            out.update(part(_BR.sub('<BR>', _require_nfc(fh.read(), os.path.basename(path))),
                            mark_calls=mark_calls))
    return out


_VERSE_MARK = re.compile(r'//\s*Dhp_(\d+[ab]?)\s*//')
_RAW_PAGE = re.compile(r'\[page (?:<span class="red"><sup>)?(\d+)')


@functools.lru_cache(maxsize=None)
def verse_pages(volume: str) -> dict:
    """`{verse number: page}` where each verse STARTS, from the marks `// Dhp_N //` that
    GRETIL puts at the END of each verse (and that `cuerpo` removes from the text). Only the Dhammapada.

    The page is that of the verse's first line, not counting the vagga's title: that goes
    before, sometimes at the foot of the previous page, and the verse starts on the next (v. 21:
    the title on p. 6, the verse on p. 7). `143a` and `143b` go with their letter; the rest,
    with the number. `collate` uses it to site the PTS window, which the table cites
    by verse (`Dhp 1-20`) and not by page (2026-10-23)."""
    if volume != 'Dhp':
        return {}
    plain, pages = '', []
    for path in rutas(volume):
        z = _PAGE.split(open(path, encoding='utf-8').read())
        for i in range(1, len(z), 2):               # page by page, like `part`: the notes of
            c = _NOTES.sub(lambda m: _en_blanco(m.group(0)), z[i + 1])   # one do not touch the mark
            h = _HEAD.match(c)                                          # of the next
            if h:
                c = _en_blanco(c[:h.end()]) + c[h.end():]
            pages.append((len(plain), int(z[i])))
            plain += c
    marks = list(_VERSE_MARK.finditer(plain))
    out = {}
    for k, m in enumerate(marks):
        start = marks[k - 1].end() if k else 0
        masc = re.sub(r'<[^>]+>', lambda x: _en_blanco(x.group(0)), plain[start:m.start()])
        position, desplaza = start, 0
        for line in masc.split('\n'):
            if len(_PALI_LETTERS.findall(line)) >= 2 and 'vagg' not in line.lower():
                position = start + desplaza
                break
            desplaza += len(line) + 1
        before = [n for q, n in pages if q <= position]
        out[m.group(1)] = before[-1] if before else pages[0][1]
    return out


_VIMANA = re.compile(r'Vv_[IVX]+,\d+\[=(\d+)\]\.')


@functools.lru_cache(maxsize=None)
def vimana_pages(volume: str) -> dict:
    """`{vimāna number: page}` where the FIRST verse of each is, from the reference
    `Vv_I,1[=1].1` GRETIL puts before each verse (and that `cuerpo` removes from the text).
    Only the Vimānavatthu: the table cites it by unit (`Vv 5`) and the VRI's P mark is not
    of this edition (Jayawickrama 1977): measured on 2026-10-26, it agrees in 27 of 84 and in 53
    marks a page earlier. The number in brackets is that of the table and SuttaCentral
    (checked against the VRI's text in the 84 with a paragraph).

    **Also the Petavatthu** (2026-10-26): its GRETIL file labels the verses the same way,
    `Vv_I,1[=1].1` (with «Vv»), and the number in brackets is that of the row (`Pv 1`…`Pv 51`).
    Pv 48 lacks the label (its verse does not carry it) and it is taken from its numbered title
    («<b>48 Akkharukkhapetavatthu</b>»); where both are there they give the same page (50 of 50)."""
    if volume not in ('Vv', 'Pv'):
        return {}
    out, titles = {}, {}
    for path in rutas(volume):
        z = _PAGE.split(open(path, encoding='utf-8', newline=None).read())
        for i in range(1, len(z), 2):
            body_ = _NOTES.sub('', z[i + 1])
            for m in _VIMANA.finditer(body_):
                out.setdefault(int(m.group(1)), int(z[i]))
            if volume == 'Pv':
                for m in _PV_TITLE.finditer(body_):
                    titles.setdefault(int(m.group(1)), int(z[i]))
    for n, p in titles.items():
        out.setdefault(n, p)
    return out


def niddesa_pages(volume: str) -> dict:
    """`{niddesa number: page}` where the FIRST verse of each is, from the label
    `Nidd_I.2:1` GRETIL puts after each root verse of the Mahāniddesa (and that `cuerpo` removes from the
    text). The table cites it by unit (`Nidd I 2`), not by page (2026-10-26)."""
    if volume != 'Nidd I':
        return {}
    out = {}
    for path in rutas(volume):
        z = _PAGE.split(open(path, encoding='utf-8', newline=None).read())
        for i in range(1, len(z), 2):
            for m in _NIDDESA.finditer(_NOTES.sub('', z[i + 1])):
                out.setdefault(int(m.group(1)), int(z[i]))
    return out


_NIDDESA = re.compile(r'Nidd_I\.(\d+):\d+')
_CARIYA = re.compile(r'Cp_([IVX]+),(\d+)\.\d+')


@functools.lru_cache(maxsize=None)
def cariya_pages(volume: str) -> dict:
    """`{(vagga, cariya): page}` where the FIRST verse of each cariya is, from the reference
    `Cp_I,1.1` GRETIL puts before each verse (and that `cuerpo` removes from the text). Only the
    Cariyāpiṭaka (2026-10-29): the table cites it by unit (`Cp 1.1`, vagga and cariya) and the VRI's
    P mark is of another pagination (pp. 73–102; GRETIL, Jayawickrama's 1974 edition, pp.
    1–37). All 35 come out."""
    if volume != 'Cp':
        return {}
    out = {}
    for path in rutas(volume):
        z = _PAGE.split(open(path, encoding='utf-8', newline=None).read())
        for i in range(1, len(z), 2):
            for m in _CARIYA.finditer(_NOTES.sub('', z[i + 1])):
                r = [_ROMAN_NUMERALS[x] for x in m.group(1)]
                v = sum(-x if k + 1 < len(r) and x < r[k + 1] else x for k, x in enumerate(r))
                out.setdefault((v, int(m.group(2))), int(z[i]))
    return out
_BV_VERSE = re.compile(r'Bv_(\d+)\.(\d+)')
#: where each VRI chapter starts in GRETIL's edition: `{VRI chapter: (GRETIL
#: chapter, verse)}`. Jayawickrama joins in his chapter 2 the Sumedhakathā (VRI 2) and the
#: Dīpaṅkara (VRI 3, from its verse 188, after «Sumedhakathā niṭṭhitā», p. 21), so from 4 on
#: his number goes one behind.
_BV_CHAPTERS = {1: (1, 1), 2: (2, 1), 3: (2, 188), **{n: (n - 1, 1) for n in range(4, 30)}}


@functools.lru_cache(maxsize=None)
def buddhavamsa_pages() -> dict:
    """`{VRI chapter: page}` where its first verse is in GRETIL, by the label
    `Bv_2.188` GRETIL puts after each verse (and that `cuerpo` removes from the text). The table cites the
    Buddhavaṃsa by chapter (`Bv 3`) and the VRI's P mark is of another pagination (pp. 1–68;
    GRETIL, Jayawickrama's 1974 edition, pp. 1–102). All 29 come out (2026-10-29)."""
    where = {}
    for path in rutas('Bv'):
        z = _PAGE.split(open(path, encoding='utf-8', newline=None).read())
        for i in range(1, len(z), 2):
            for m in _BV_VERSE.finditer(_NOTES.sub('', z[i + 1])):
                where.setdefault((int(m.group(1)), int(m.group(2))), int(z[i]))
    return {n: where[c] for n, c in _BV_CHAPTERS.items() if c in where}


_PV_TITLE = re.compile(r'<b>\s*(\d{1,2})\s+[^<]*?vatthu')


_ROMAN_NUMERAL_ONLY = re.compile(r'([IVX]+)\.')
_ROMAN_NUMERALS = {'I': 1, 'V': 5, 'X': 10}


@functools.lru_cache(maxsize=None)
def chapter_pages(volume: str) -> dict:
    """`{chapter number: page}` where each chapter STARTS, from the lines that only
    carry its Roman numeral (`I.` … `IX.`). Only the Khuddakapāṭha: the table cites it by
    unit (`Khp 5`) and the VRI's P mark is of another edition (that of Khp 8 says p. 6 and here
    it starts on 7). Measured on 2026-10-24: pp. 1, 1, 2, 2, 2, 3, 6, 7, 8."""
    if volume != 'Khp':
        return {}
    out = {}
    for n, pg in sorted(paginas(volume).items()):
        for line in pg.texto.split('\n'):
            m = _ROMAN_NUMERAL_ONLY.fullmatch(line.strip('\xa0 '))
            if m:
                r = [_ROMAN_NUMERALS[x] for x in m.group(1)]
                v = sum(-x if i + 1 < len(r) and x < r[i + 1] else x for i, x in enumerate(r))
                out.setdefault(v, n)
    return out


def _en_blanco(t: str) -> str:
    """The same in blanks, **with its line breaks**: the length and the lines do not change."""
    return re.sub(r'[^\n]', ' ', t)


_BR = re.compile(r'<br\s*/?>')
_PALI_LETTERS = re.compile(r'[^\W\d_]{2,}')


def numbers(volume: str) -> list:
    """The page numbers of a volume, with those reviewed from the scan."""
    if volume in TRANSCRIBED:
        from foureditions.sources import transcriptions
        return sorted(transcriptions.reviewed(volume))
    return sorted(page_numbers(volume) | {n for v, n in reviewed() if v == volume})


@functools.lru_cache(maxsize=None)
def page_numbers(volume: str) -> frozenset:
    """`set(paginas(volume))` without building the pages (2026-11-23): `pts.books` only wants each
    volume's first and last page, and parsing the whole volume for that cost ~6.5 s per collation
    process. The same page marks, read from the same text (`_pages`)."""
    out = set()
    for path in rutas(volume):
        with open(path, encoding='utf-8', newline=None) as fh:
            text = _BR.sub('<BR>', _require_nfc(fh.read(), os.path.basename(path)))
        out.update(int(n) for n in _PAGE.findall(text))
    return frozenset(out)


# ─────────────────── what GRETIL lacks: the scan, reviewed by Jorge
#: In SN II GRETIL's file is broken from 109 to 116 (the text of
#: 109 is cut mid-word and continues with the end of 116). Those pages
#: were read from the scan —by OCR the first four, by eye the others— and
#: Jorge corrected them against the book in the review tool. They count
#: when he gives them as reviewed; before, they do not exist.
REVISION = project_path('revision-pts')
_SUPERSCRIPTS = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')
_SUPERSCRIPT = re.compile(r'\s*([⁰¹²³⁴⁵⁶⁷⁸⁹]+)')
_FOOTER = re.compile(r'^\s*[⁰¹²³⁴⁵⁶⁷⁸⁹]')


#: Internal marks of `to_html`, of single use while the page is written: an editor's
#: call to a source (`⁽ᵃ⁾`, by number in `llamadas`) and a note call opening a
#: line (it must not be glued to what is above).
SOURCE_CALL = '\ue000{}\ue001'
INITIAL_CALL = '\ue002{}\ue003'
_SOURCE_CALL = re.compile('\ue000(\\d+)\ue001')
_LINE_CALL = re.compile('\ue002(\\d+)\ue003')
_BEFORE_SUPERSCRIPT = re.compile('[ \\t]+(\ue000\\d+\ue001)(?=[⁰¹²³⁴⁵⁶⁷⁸⁹])')
_AT_END = re.compile('[ \\t]+(\ue000\\d+\ue001)[ \\t]*$', re.M)
_NOTE_DASH = '-' * 74


def _red(n: str) -> str:
    return f'<span class="red"><sup>{n}</sup></span>'


def distribute_sheet(numero: int, sheet: str, where_footer=None) -> tuple:
    """`(what is above, body, foot)` of a sheet, as lists of lines."""
    _require_nfc(sheet, f'hoja {numero}')
    renglones = [r.rstrip() for r in elementary.remove(sheet, '\r').split('\n') if r.strip()]
    renglones = [r for r in renglones if r.strip() != 'Digitized by Google']
    i = 0                       # the running head: what is above without lower case
    while i < len(renglones) and not re.search(r'[a-zāīūṃṅñṭḍṇḷ]', renglones[i]):
        i += 1
    j = where_footer(renglones, i) if where_footer else next(
        (k for k in range(i, len(renglones)) if _FOOTER.match(renglones[k])), len(renglones))
    body_, footer = renglones[i:j], renglones[j:]
    while footer and footer[-1].strip().isdigit():        # the sheet signature
        footer.pop()
    while body_ and body_[-1].strip().isdigit():
        body_.pop()
    return renglones[:i], body_, footer


def to_html(numero: int, heading: str, body_: list, footer: list, titles=(), calls=(),
           state: str = 'reviewed') -> str:
    """A page in the format of GRETIL's files (Jorge, 2026-11-10).

    What GRETIL does not have goes where its reader does not put it into the text: the state, in a
    comment before the page mark; `titulos` (what is at the top of the sheet that today
    reaches neither the body nor the running head) and the calls to sources, in empty marks with
    the datum in an attribute."""
    t = '\n'.join(body_)
    t = _AT_END.sub(r'\1', _BEFORE_SUPERSCRIPT.sub(r'\1', t))
    t = html.escape(t, quote=False).replace('||||', '|| ||')
    t = _SUPERSCRIPT.sub(lambda m: _red(m.group(1).translate(_SUPERSCRIPTS)), t)
    t = _LINE_CALL.sub(lambda m: _red(m.group(1)), t)
    t = _SOURCE_CALL.sub(lambda m: '<span class="source-call" data-call="'
                            + html.escape(calls[int(m.group(1))], quote=True) + '"></span>', t)
    for rare in ('m̐', 'm̄', 'ṁ'):                  # the same ṃ, with another sign
        t = t.replace(rare, 'ṃ')
    s = [f'<!-- page-status: {state} --><b>[page {numero:03d}]</b><BR>\n']
    if heading:
        s.append(f'<i>{html.escape(heading, quote=False)}</i><BR>\n')
    if titles:
        s.append('<span class="page-title" data-text="'
                 + html.escape(' / '.join(titles), quote=True) + '"></span>')
    if body_:
        s.append(''.join(r + '<BR>\n' for r in t.split('\n')))
    if footer:
        s.append(f'<span class="red">{_NOTE_DASH}<BR>\n')
        s += [html.escape(r.translate(_SUPERSCRIPTS), quote=False) + '<BR>\n' for r in footer]
        s.append('</span><BR>\n')
    return ''.join(s)


def read_block(block: str, numero: int) -> Page:
    """The page resulting from reading with `part` what `to_html` wrote."""
    pg = part(block, abrevia=False)[numero]
    return Page(pg.numero, pg.encabezado, pg.texto.rstrip('\n'), pg.aparato)


def html_document(title: str, nota: str, bloques: list) -> str:
    """A whole file with the pages of `to_html`."""
    return (f'<html><head><meta charset="utf-8"><title>{html.escape(title)}</title></head><body>\n'
            f'<!-- {nota} -->\n<hr>\n' + ''.join(bloques) + '<hr>\n</body></html>\n')


def sheet_to_html(numero: int, sheet: str, where_footer=None) -> str:
    arriba, body_, footer = distribute_sheet(numero, sheet, where_footer)
    return to_html(numero, ' '.join(arriba), body_, footer)


def of_sheet(numero: int, sheet: str, where_footer=None) -> Page:
    """A reviewed sheet (the running head at the top, the body, the footnotes
    at the bottom, as in the book) in the conventions of the base."""
    return read_block(sheet_to_html(numero, sheet, where_footer), numero)


@functools.lru_cache(maxsize=None)
def reviewed() -> dict:
    """`{(volume, page): Pagina}` of the pages read from the scan that
    Jorge gave as reviewed (`revision-pts/`)."""
    return {key: of_sheet(key[1], text) for key, text in _reviewed_sheets().items()}


def html_reviewed(volume: str) -> list:
    """The pages read from the scan of a volume, as `to_html` blocks."""
    return [sheet_to_html(p, text) for (v, p), text in sorted(_reviewed_sheets().items()) if v == volume]


def _reviewed_sheets() -> dict:
    """`{(volume, page): sheet}` of those read from the scan and given as reviewed."""
    import json
    try:
        with open(os.path.join(REVISION, 'decisiones.json'), encoding='utf-8') as fh:
            decision = json.load(fh)['decisiones']
        with open(os.path.join(REVISION, 'hojas.json'), encoding='utf-8') as fh:
            sheets = json.load(fh)['hojas']
    except FileNotFoundError:
        return {}
    out = {}
    for key, d in decision.items():
        parts = key.split('|')
        if len(parts) != 3 or parts[2] != 'ocr' or d.get('estado') != 'coincide':
            continue
        sheet = sheets.get(key)
        if sheet is None:        # reviewed without changing anything: what was read holds
            with open(project_path('ocr-pts', parts[0].replace(' ', '-') + '.json'),
                      encoding='utf-8') as fh:
                text = json.load(fh)[parts[1]]['texto']
        else:
            text = sheet['libro']
        out[(parts[0], int(parts[1]))] = text
    return out


# ─────────────── what GRETIL carries wrongly: corrected against the scan
CORRECTIONS = os.path.join(REVISION, 'correcciones-gretil.json')
#: the characters layer (`PLAN-caracteres-gretil.md`, phase 5): apart from
#: Jorge's, same format; it is read together with it, and removing the file leaves it without effect
CHARACTER_LAYER = os.path.join(REVISION, 'capa-caracteres.json')


@functools.lru_cache(maxsize=None)
def corrections(part: str | None = 'texto') -> dict:
    """`{(volume, page): [correction]}` of one part of the page (`parte`: the body, `texto`, when
    absent; `aparato` the footnotes; `encabezado`), all parts with `part=None` (what `corregida`
    applies); only those approved by Jorge, and then
    those of the characters layer (`capa-caracteres.json`, apart from his). It is the
    corrections layer of THIS source: each one says what GRETIL carries, what
    the book prints and how it was checked (`revision-pts/correcciones-gretil.json`)."""
    import json
    todas = []
    for path in (CORRECTIONS, CHARACTER_LAYER):       # Jorge's first
        try:
            with open(path, encoding='utf-8') as fh:
                todas += json.load(fh)['correcciones']
        except FileNotFoundError:
            pass
    out = {}
    for c in todas:
        if c.get('aprobada'):
            _require_nfc(c['de'] + c['a'], f"corrección de {c['volumen']} {c['pagina']}")
            if part is not None and c.get('parte', 'texto') != part:
                continue
            out.setdefault((c['volumen'], c['pagina']), []).append(c)
    return out


def corregida(volume: str, pg: Page) -> Page:
    """The page with its approved corrections put. A correction goes to the body (`texto`) unless
    its `parte` says `aparato` (the footnotes) or `encabezado`. One that does not fit —GRETIL does
    not carry there what the correction says, or not as many times as it says— is not applied
    halfway: it complains."""
    cs = corrections(None).get((volume, pg.numero))
    if not cs:
        return pg
    fields = {'encabezado': pg.encabezado, 'texto': pg.texto, 'aparato': pg.aparato}
    for c in cs:
        field = c.get('parte', 'texto')
        fields[field] = _apply(fields[field], c['de'], c['a'], c.get('veces', 1),
                               f'{volume} {pg.numero} ({field})')
    return Page(pg.numero, fields['encabezado'], fields['texto'], fields['aparato'])


def _apply(t: str, de: str, a: str, veces: int, where: str) -> str:
    """`t` with `de` replaced by `a`, if `de` is there exactly `veces` times; otherwise an error.

    A correction is written against GRETIL's plain text, where a note call is its bare digits
    (`ayaṃ4`). In a page with its calls marked (`marked_pages`) each digit run of `de` matches a
    marked call or the same bare digits, and a digit run of `a` carried over from `de` keeps its
    mark; one `a` drops is a call the correction removed. Without marks it is a plain replace."""
    if CALL_OPEN not in t:
        if t.count(de) != veces:
            raise ValueError(f"la corrección de {where} no encaja: {de!r} está {t.count(de)} veces")
        return t.replace(de, a)
    pieces = re.split(r'(\d+)', de)
    pattern = ''.join(f'(?:{CALL_OPEN}(?P<m{k}>{re.escape(x)}){CALL_CLOSE}|{re.escape(x)})'
                      if k % 2 else re.escape(x) for k, x in enumerate(pieces))
    found = list(re.finditer(pattern, t))
    if len(found) != veces:
        raise ValueError(f"la corrección de {where} no encaja: {de!r} está {len(found)} veces")
    digits_de = pieces[1::2]

    def replacement(m):
        marked = [m.group(f'm{k}') is not None for k in range(1, len(pieces), 2)]
        out, used = [], [False] * len(digits_de)
        for k, x in enumerate(re.split(r'(\d+)', a)):
            if k % 2:
                j = next((j for j, d in enumerate(digits_de) if d == x and not used[j]), None)
                if j is not None:
                    used[j] = True
                    if marked[j]:
                        x = CALL_OPEN + x + CALL_CLOSE
            out.append(x)
        return ''.join(out)
    return re.sub(pattern, replacement, t)


def _omission_symbol(volume: str, pg: Page) -> Page:
    """In the Saṃyutta, the abbreviation sign is delivered as `°` and not `º`.

    GRETIL carries neither: it writes the abbreviation with a hyphen and
    `cuerpo` recovers it as `º`. In the five volumes of the Saṃyutta it is
    normalised to `°`; the rest of the page —characters, breaks and format— stays
    the same, and GRETIL's files are not touched (Jorge, 2026-10-21)."""
    if not volume.startswith('SN ') or 'º' not in pg.texto:
        return pg
    return Page(pg.numero, pg.encabezado, pg.texto.replace('º', '°'), pg.aparato)


def page(volume: str, numero: int):
    """A page, with the approved corrections put. Where GRETIL's file is broken (SN II 109–116) the
    one read from the scan and reviewed holds; if it is not yet reviewed, None (and of 109,
    the little GRETIL carries). In the Saṃyutta, the abbreviation sign comes out `°`."""
    if volume in TRANSCRIBED:
        from foureditions.sources import transcriptions
        return transcriptions.reviewed(volume).get(numero)
    pg = reviewed().get((volume, numero))
    if pg is not None:
        return _omission_symbol(volume, pg)
    pg = paginas(volume).get(numero)
    return None if pg is None else \
        _omission_symbol(volume, corregida(volume, pg))


def clean_page(volume: str, numero: int):
    """`(page, calls)`: the page as `page` gives it, but **without its note calls**, and where
    each call stood: a tuple of `(line, column, label)` — `line` counts the lines of the body
    that are not empty, from 1 (the book's lines: GRETIL keeps the book's layout), `column` is
    where the call stood in that line of the clean text, `label` its number as printed.

    `calls` is `None` where the page does not come from GRETIL's marked text —read from the scan
    and reviewed (`reviewed`), or transcribed (`TRANSCRIBED`)—: there the calls are bare digits
    and `pts.clean` still takes them out by its rule. Without the marks, the text is
    `page(volume, numero).texto`, letter for letter (`tests/test_pts_clean.py`)."""
    if volume in TRANSCRIBED:
        return page(volume, numero), None
    pg = reviewed().get((volume, numero))
    if pg is not None:
        return _omission_symbol(volume, pg), None
    pg = marked_pages(volume).get(numero)
    if pg is None:
        return None, None
    pg = _omission_symbol(volume, corregida(volume, pg))
    lines, calls, n = [], [], 0
    for line in pg.texto.split('\n'):
        if CALL_OPEN in line:
            out, last = [], 0
            for m in _MARKED_CALL.finditer(line):
                out.append(line[last:m.start()])
                calls.append((n + 1, len(''.join(out)), m.group(1)))
                if _CALL_LETTER.search(m.group(1)):
                    # GRETIL's `<sup>` takes in text of the page (Yam I 361 `2 pahº ti? *3`,
                    # Yam II 91 `4* ñāṇena4`): only the numbers at its ends are the call
                    out.append(m.group(1).strip('0123456789'))
                last = m.end()
            out.append(line[last:])
            line = ''.join(out)
        if line.strip():
            n += 1
        lines.append(line)
    return Page(pg.numero, pg.encabezado, '\n'.join(lines), pg.aparato), tuple(calls)


# ───────────────────────────────────────── against the base, while it exists
def compara(detail: int = 25) -> dict:
    """What the collation would receive from GRETIL against what it receives today from the
    base: the words of each page after `pts.clean` and `pali_norm`."""
    import collections
    import difflib
    from foureditions.alignment import collate as co
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import pts as pts

    def words(raw: str, libro: int) -> list:
        clean, _ = pts.split_editorial(pts.clean(raw))
        return co._for_collation(pn.normalize(clean, 'pts', libro=libro,
                                             fold_case=False)).split()
    total = collections.Counter()
    kinds, where = collections.Counter(), {}
    for volume in FILES:
        g, book = paginas(volume), pts.book(volume).book_no
        equal = n = 0
        for p in pts.pages(volume, raw=True):
            if p.page_no not in g:
                total['páginas que GRETIL no trae'] += 1
                continue
            n += 1
            x, y = words(g[p.page_no].texto, book), words(p.text, book)
            total['palabras'] += len(y)
            total['º en la base'] += p.text.count('º')
            total['º recuperados'] += g[p.page_no].texto.count('º')
            if x == y:
                equal += 1
                continue
            for op, i1, i2, j1, j2 in difflib.SequenceMatcher(
                    None, x, y, autojunk=False).get_opcodes():
                if op != 'equal':
                    k = (' '.join(x[i1:i2])[:40], ' '.join(y[j1:j2])[:40])
                    kinds[k] += 1
                    where.setdefault(k, f'{volume} {p.page_no}')
        print(f'{volume:<7} páginas con las mismas palabras: {equal:>4} de {n:>4}')
        total['páginas'] += n
        total['páginas iguales'] += equal
    total['diferencias'] = sum(kinds.values())
    print(dict(total))
    for k, n in kinds.most_common(detail):
        print(f'{n:>5}  GRETIL «{k[0]}» · base «{k[1]}»   ({where[k]})')
    return dict(total)


def main(argv: list) -> int:
    if '--compara' in argv:
        compara()
        return 0
    args = [a for a in argv if not a.startswith('--')]
    if len(args) < 2:
        print(__doc__)
        return 1
    p = page(args[0], int(args[1]))
    if p is None:
        print('GRETIL no trae esa página')
        return 1
    print(p.encabezado, '\n')
    print(p.texto)
    print('\n— notas al pie —')
    print(p.aparato)
    return 0


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
