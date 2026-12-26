# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Table of verse equivalences of the Jātaka: VRI ↔ PTS (GRETIL), Thai and Sinhalese (BJT).

Writes `revision-ja/equivalencias_ja.tsv` (one row per VRI verse) and
`revision-ja/equivalencias_ja_cifras.json`. The pairing is that of `../metric-analyzer`
(its phonetic-metrical fingerprint, `puntuacion_versos` and the monotonic alignment `alinear_versos`,
threshold 0.60), imported as a library: **nothing is written there**, not even its `__pycache__`.

The three editions, as they are read (checked in the files, 2026-10-29):

* **VRI** (`s0513m`, `s0514m`): a jātaka starts at its numbered subtitle («51.Mahāsīlavajātakaṃ»;
  the first of each nipāta does not carry it) and ends at its colophon «…jātakaṃ ‹ordinal›.». A verse is
  a stanza, from `gatha1` to `gathalast`. Out: the index of each vagga (`tassuddānaṃ`,
  `vagguddānaṃ` and the stanza following) and the prose (`bodytext`; the Kuṇāla, Ja 536, carries it in its mūla).
* **PTS** (GRETIL `jatak1ou`…`jatak6ou`, Fausbøll): each verse of the jātaka goes in a block
  `<span class="blue">Ja_I,1.1(=1).1: … || Ja_I:1 ||</span>` —nipāta, vagga.jātaka, number of the
  jātaka in the canon, number of the verse in the jātaka; and at the close, the running number—. A blue block
  without a label is the other half of the previous verse, after a page break. The prose (the commentary)
  stays out. `JaNi_N` is the Nidānakathā (vol. I, pp. 1–94), not included. 16 jātakas it does not repeat
  and refers to another (`REFERS`); in Ja 5 the verse goes inside the prose (`IN_PROSE`).
* **Thai** (`27-`/`28-Jataka`): the stretch of each jātaka is the table's `se_loc`
  (Ja 546 and 547 lack it: `SPANS_WITHOUT_TABLE`, here, without touching the table). Its `[N]`
  is not a verse (in the long ones it groups several), so it is aligned **line against line** —both
  print half a verse per line— and each VRI verse gets the stretch of lines that matches.

* **Sinhalese** (`kn-jat` … `kn-jat-22-10`, the mūla): a verse is a `gatha` entry with its printed
  number; the unnumbered `gatha` after «tassuddānaṃ» are the index and stay out. Its title goes
  sometimes after the verses and sometimes before, so it is not cut by jātaka: **the whole book** is aligned
  (band `BJT_BAND`), with the VRI's jātakas in the BJT's order (`BJT_ORDER`).

The VRI and the PTS number the Mahānipāta in another order (`VRI_TO_PTS`, measured with the cross table of
536–547: each matches its pair with 0.70–0.75 and the others with 0.06–0.39).

Usage: python3 emparejar_ja.py   (about 13 minutes) · --capa (the links layer, revision-ja/enlaces.json)
"""

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.alignment.pair_ja')

from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
import collections
import csv
import html
import json
import os
import re
import sys
import time

ROOT = workspace_root()
ANALYZER = os.path.join(os.path.dirname(ROOT), 'metric-analyzer')

from foureditions.sources import bjt as bjt                                                         # noqa: E402
from foureditions.alignment import pali_norm as pn                                             # noqa: E402
from foureditions.sources import se as se                                                          # noqa: E402
from foureditions.sources import vri as vri                                                         # noqa: E402


def _analyzer():
    """metric-analyzer, only when pairing: `build_foureditions` reads from here the text of each
    jātaka and must not depend on it. Nothing is written in its `__pycache__`."""
    sys.dont_write_bytecode = True
    if ANALYZER not in sys.path:
        sys.path.insert(0, ANALYZER)
    from src.emparejar_snp import UMBRAL, alinear_versos
    from src.equivalencias import Verso
    return UMBRAL, alinear_versos, Verso

GRETIL = project_path('gretil', 'Pali Text Society Edition (Ee)', '2_sut', '5_khudd',
                      'jatak{}ou.htm')
OUTPUT = project_path('revision-ja', 'equivalencias_ja.tsv')
FIGURES = project_path('revision-ja', 'equivalencias_ja_cifras.json')
#: VRI number → PTS number, where they differ (the Mahānipāta)
VRI_TO_PTS = {542: 546, 544: 542, 545: 544, 546: 545}
#: band of the alignment of Thai lines (that of metric-analyzer's `alinear_thai`)
LINE_BAND = 200
#: the two jātakas without `se_loc` in the table: from the title to the colophon in `28-Jataka-2.txt` (2026-10-29)
SPANS_WITHOUT_TABLE = {546: '28-Jataka-2.txt:8712-10064',       # «9 vidhurajātakaṁ» … «vidhurajātakaṁ navamaṁ.»
                    547: '28-Jataka-2.txt:10069-12487'}      # «10 vessantarajātakaṁ» … «mahāvessantarajātakaṁ dasamaṁ.»
#: the jātakas the PTS does not repeat: it writes «… āvibhavissati» and refers to the one telling it whole
#: (read in GRETIL, 2026-10-29). Target number in the VRI's numbering.
_UMMAGGA, _KUNALA = 'Mahāummagga (Ja 542 = PTS 546)', 'Kuṇāla (Ja 536)'
REFERS = {110: _UMMAGGA, 111: _UMMAGGA, 112: _UMMAGGA, 170: _UMMAGGA, 192: _UMMAGGA,
          341: _KUNALA, 350: _UMMAGGA, 364: _UMMAGGA, 441: 'Puṇṇaka, el Vidhura (Ja 546 = PTS 545)',
          452: _UMMAGGA, 464: _KUNALA, 470: 'Sudhābhojana (Ja 535)', 471: _UMMAGGA,
          500: _UMMAGGA, 508: _UMMAGGA, 517: _UMMAGGA}
#: those the PTS does carry, but with the verse inside the prose, without a blue block
IN_PROSE = (5,)
_CALL = re.compile(r'<span class="red"><sup>[^<]*</sup></span>')
_CALL_N = re.compile(r'<span class="red"><sup>([^<]*)</sup></span>')
#: how many times each correction of the layer was applied in the verses (`id` → times): to measure
APPLIED = collections.Counter()


def _clean(t):
    t = t.replace('ṁ', 'ṃ').replace('’', "'").replace('‘', "'")
    return re.sub(r'\s+', ' ', t).strip()


# ---------------------------------------------------------------- VRI
#: a half-verse the VRI types as a subtitle, with the jātaka's number in front and without its own
#: paragraph number (3 is missing): «152 Asamekkhitakammantaṃ, turitābhinipātinaṃ.», first line of
#: Ja 152 (Jorge, 2026-10-29: "yes"). The only such subtitle in the Jātaka (measured).
VERSE_IN_SUBTITLE = {('s0513m', '2'): 152}


def vri_verses():
    """{jātaka: [(paragraph `archivo:número@página M`, text, [lines])]}"""
    out, cur, skip, est, ini = collections.defaultdict(list), 1, 0, [], None

    def close():
        nonlocal est, ini
        if est and cur:
            out[cur].append((ini, _clean(' '.join(est)), [_clean(x) for x in est]))
        est, ini = [], None

    for f in ('s0513m', 's0514m'):
        for p in vri.paragraphs(f):
            for rend, t in p.layout:
                if rend in ('title', 'subhead', 'centre'):
                    skip = 0                   # the index ends even if its stanza does not close
                if rend == 'subhead' and VERSE_IN_SUBTITLE.get((f, p.number)) == int(re.match(r'\d*', t).group(0) or 0):
                    close()
                    cur = VERSE_IN_SUBTITLE[(f, p.number)]
                    rend, t = 'gatha1', re.sub(r'^\d+\s+', '', t)
                if rend == 'subhead':
                    m = re.match(r'(\d+)\.', t)
                    if m:
                        close()
                        cur = int(m.group(1))
                    continue
                if rend == 'centre':
                    close()
                    if re.search(r'jātakaṃ\s+\S+\.?$', t.strip()):
                        cur += 1                # the next one, even if it carries no subtitle
                    continue
                if 'uddān' in t.lower() and not str(rend).startswith('gatha'):
                    close()
                    skip += 1                  # «tassuddānaṃ»: the following stanza is the index
                    continue
                if skip:
                    if rend == 'gathalast':
                        skip -= 1
                    continue
                if str(rend).startswith('gatha'):
                    if rend == 'gatha1' and est:            # a stanza without gathalast
                        close()
                    if not est:
                        ini = f'{f}:{p.number}@{p.pages.get("M", "")}'
                    est.append(t)
                    if rend == 'gathalast':
                        close()
    close()
    return out


_VRI_CACHE = {}


def vri_jataka_text(n: int) -> str:
    """The VRI verses of jātaka `n`, together: what the quarantine measures against the Thai
    (Jorge, 2026-10-29: "take it out of quarantine"). The table's reference (`s0513m:1`) is ambiguous."""
    if not _VRI_CACHE:
        _VRI_CACHE.update(vri_verses())
    return ' '.join(t for _, t, _ in _VRI_CACHE.get(n, []))


LAYER = project_path('revision-ja', 'enlaces.json')


#: the VRI paragraph where the title of each jātaka whose row does not resolve it is (Jorge,
#: 2026-10-29: "the problem with the vri of the jataka has to be solved"). In the rest, paragraph number and
#: Burmese page give the jātaka (541 of 547, measured). Ja 1 and 521 had no page; Ja 152, 536, 546
#: and 547, paragraph: theirs is the one carrying their title behind the last verse of the previous one (that of
#: Ja 152, a verse typed as `subhead`, «152 Asamekkhitakammantaṃ…»), as in the Sutta Nipāta.
VRI_WITHOUT_TABLE = {1: ('s0513m:1', '1.0001'), 152: ('s0513m:2', '1.0036'), 521: ('s0514m:1', '2.0001'),
                 536: ('s0514m:289', '2.0113'), 546: ('s0514m:1345', '2.0275'), 547: ('s0514m:1654', '2.0311')}

#: the BJT page of the 40 rows `enlace_bjt` did not give theirs (Jorge, 2026-10-29: "yes,
#: write the layer"): {jātaka: (page, the one the table had)}. 35 are the leaf of the
#: edition's index, which the build did not accept because it checked against a single VRI paragraph (with the
#: whole jātaka, 0.45–1.00, and the same page as the first paired verse; Ja 536, the Kuṇāla,
#: on p. 378 of its title, with the prose the VRI also carries). Ja 542–546 are the page of the
#: first verse in the verse table: `enlace_bjt` walks the Mahānipāta in the VRI's order and the
#: BJT orders it like the PTS (`BJT_ORDER`), so each one fell into another jātaka (0.08–0.16).
BJT_WITHOUT_TABLE = {1: ('kn-jat:2', ''), 10: ('kn-jat:4', ''), 15: ('kn-jat:6', ''), 16: ('kn-jat:6', 'kn-jat:2'),
                 20: ('kn-jat:8', 'kn-jat:4'), 23: ('kn-jat:10', 'kn-jat:4'), 28: ('kn-jat:12', 'kn-jat:6'),
                 29: ('kn-jat:12', 'kn-jat:6'), 30: ('kn-jat:12', 'kn-jat:6'), 40: ('kn-jat:16', 'kn-jat:10'),
                 50: ('kn-jat:20', 'kn-jat:14'), 60: ('kn-jat:24', 'kn-jat:18'), 70: ('kn-jat:28', 'kn-jat:22'),
                 71: ('kn-jat:30', 'kn-jat:22'), 77: ('kn-jat:32', 'kn-jat:26'), 80: ('kn-jat:32', 'kn-jat:26'),
                 90: ('kn-jat:36', 'kn-jat:30'), 94: ('kn-jat:38', 'kn-jat:32'), 100: ('kn-jat:40', 'kn-jat:34'),
                 108: ('kn-jat:44', 'kn-jat:38'), 110: ('kn-jat:44', 'kn-jat:38'), 112: ('kn-jat:46', 'kn-jat:40'),
                 115: ('kn-jat:46', 'kn-jat:40'), 117: ('kn-jat:48', 'kn-jat:42'), 120: ('kn-jat:48', 'kn-jat:42'),
                 130: ('kn-jat:52', 'kn-jat:46'), 139: ('kn-jat:56', 'kn-jat:50'), 140: ('kn-jat:56', 'kn-jat:50'),
                 150: ('kn-jat:60', 'kn-jat:54'), 152: ('kn-jat:62', 'kn-jat:56'), 200: ('kn-jat:92', 'kn-jat:84'),
                 230: ('kn-jat:110', 'kn-jat:102'), 278: ('kn-jat:142', 'kn-jat:132'),
                 521: ('kn-jat-15:166', 'kn-jat-15:54'), 536: ('kn-jat-18:378', 'kn-jat-15:166'),
                 542: ('kn-jat-22-6:314', 'kn-jat-18:230'), 544: ('kn-jat-22:116', 'kn-jat-18:260'),
                 545: ('kn-jat-22-6:188', 'kn-jat-18:272'), 546: ('kn-jat-22-6:228', 'kn-jat-18:286'),
                 547: ('kn-jat-22-10:354', 'kn-jat-18:304')}


def layer():
    """The links the table lacks: the Thai stretch of Ja 546 and 547, the VRI reference
    of six jātakas and the BJT page of forty."""
    rows = collections.defaultdict(dict)
    for n, location in SPANS_WITHOUT_TABLE.items():
        rows[f'Ja {n}']['se_loc'] = location
    for n, (ref, pag) in VRI_WITHOUT_TABLE.items():
        rows[f'Ja {n}'].update(cst_ref=ref, page_myanmar=pag)
    for n, (location, before) in BJT_WITHOUT_TABLE.items():
        rows[f'Ja {n}'].update(bjt_loc=location, bjt_antes=before)
    return {k: rows[k] for k in sorted(rows, key=lambda x: int(x.split()[1]))}


# ---------------------------------------------------------------- PTS
def _blue_blocks(s):
    """(position, content) of each <span class="blue">, with the nested <span> inside."""
    for m in re.finditer(r'<span class="blue">', s):
        prof, i = 1, m.end()
        for t in re.finditer(r'<span\b|</span>', s[i:]):
            prof += 1 if t.group(0) != '</span>' else -1
            if not prof:
                yield m.start(), s[i:i + t.start()]
                break


#: the note call, while the corrections are applied: `de` and `a` carry it as digits
#: glued to the word (`cetasi23`), and it is what says which of the occurrences it is
_MARK = re.compile('\x01[^\x02]*\x02')


def _with_mark(t: str) -> str:
    """A form of the corrections layer in the reader's notation: digits glued to a
    letter or a sign are the note call (`cetasi23`, `āgam'2`, `pacchā.16`); the apostrophe, straight;
    a single blank."""
    t = re.sub(r"(?<=[^\s\d])(\d+)|(\d+)(?=[^\W\d_])",
               lambda m: '\x01' + (m.group(1) or m.group(2)) + '\x02', t)
    return re.sub(r'\s+', ' ', t.replace('’', "'").replace('‘', "'").replace("';", "'")).strip()


def _correct(t: str, cs: list, count: collections.Counter) -> str:
    """The verse with the approved corrections of its page (`gretil.corrections`, the same as
    `gretil.page` puts for the other books). All their occurrences in the verse are changed, as
    `gretil.corregida` does in the whole page; a correction not in the verse belongs to
    Fausbøll's prose, which is not collated."""
    for c in cs:
        de, a = _with_mark(c['de']), _with_mark(c['a'])
        if de and de in t:
            count[id(c)] += t.count(de)
            t = t.replace(de, a)
    return t


def pts_verses(corrections: bool = True):
    """{jātaka (VRI numbering): [[label, text, running number, volume, page]]}

    With the approved corrections of the PTS layer put in (Jorge, 2026-11-10: the reader
    opened GRETIL's HTML and skipped them, when the other books read them through
    `gretil.page`); `correcciones=False` gives GRETIL's text as is."""
    from foureditions.sources import gretil
    layer = gretil.corrections() if corrections else {}
    out, last = collections.defaultdict(list), None
    for v in range(1, 7):
        s = open(GRETIL.format(v), encoding='utf-8').read()
        pages = [(m.start(), int(m.group(1))) for m in re.finditer(r'\[page (\d+)\]', s)]
        for position, b in _blue_blocks(s):
            pag = max((p for i, p in pages if i < position), default=None)
            # two labels carry note calls inside (`Ja_III,2.6(=266)<sup>2</sup>.<sup>6</sup>3`)
            b = _CALL_N.sub(lambda m: '\x01' + m.group(1) + '\x02', b)
            e = re.match(r'\s*(?:&nbsp;)*\s*(Ja_[^:&]*):', b)
            t = b[e.end():] if e else b
            shifted = re.search(r'\|\|\s*(Ja_[^|]*?)\s*\|\|', t)
            t = re.sub(r'\|\|\s*Ja_[^|]*\|\|', ' ', t)
            t = _clean(html.unescape(re.sub(r'<[^>]+>', ' ', t)).replace("';", "'"))
            cs = layer.get((f'Ja {_ROMAN_NUMERALS[v - 1]}', pag))
            if cs:
                t = _correct(t, cs, APPLIED)
            t = _clean(_MARK.sub('', t))
            label = _MARK.sub('', e.group(1)) if e else ''
            if e:
                n = int(re.search(r'\(=(\d+)\)', label).group(1))
                out[n].append([label, t, shifted.group(1) if shifted else '', v, pag])
                last = n
            elif last:
                out[last][-1][1] += ' ' + t
                if shifted:
                    out[last][-1][2] = shifted.group(1)
    vuelta = {b: a for a, b in VRI_TO_PTS.items()}
    return {vuelta.get(k, k): x for k, x in out.items()}


#: the `pts` book number of each Jātaka volume (Ja I = 30 … Ja VI = 35): the notation of
#: the PTS goes by volume (`peyyala._FORMAS_LIBRO`: Fausbøll's «etc.»)
PTS_BOOK = {v: 29 + v for v in range(1, 7)}
#: what GRETIL's blue block carries that is not the verse, measured over the 6,517 (2026-10-29): «g. ā.»
#: (gāthaṃ āha), the commentary's formula with which Fausbøll closes 82 verses; an editor's note
#: whose parenthesis GRETIL does not close (Ja 420: «(Cfr. Dhp. v. 79.», which `pts.split_editorial` does not see);
#: the editor's ones in brackets with digits or in English («[III,401.]», «[II 52|6, III 331|8]»,
#: «[S. P. p. 299.)», «[above]», «= 88-92»); the verse reference the reader did not remove
#: («Ja_6.16 ||», «|| Ja_XVI:164 ||») or the label of a verse GRETIL put in the block of the
#: previous one (Ja 496); the tail of footnotes a block swallowed (Ja 504, from the dash); a
#: loose `ḥ` at the end (Ja 398). Brackets with Pāli («[me]») stay.
_NOT_VERSE = re.compile(r'(?<!\w)g\.\s*ā\.|\(Cfr\. Dhp\. v\. 79\.'
                          r'|\[[^\]\)]*\d[^\]\)]*[\]\)]|\[above\]|=\s*\d+(?:\s*-\s*\d+)?'
                          r'|\|\|[^|]*\|\||Ja_[^\s:|]*\s*(?:\|\||:)|-{5,}.*$|\sḥ$', re.S)
_ROMAN_NUMERALS = ('I', 'II', 'III', 'IV', 'V', 'VI')
_PTS_CACHE = {}


def pts_pieces(n: int) -> tuple:
    """`(pieces, pieces without braces, book)` of the PTS of jātaka `n` (VRI numbering) for the
    collation: **only its verses** (Jorge, 2026-10-29: "fausboll added the commentary, but the
    commentary does not belong to the tipitaka"), each `(citation 'Ja IV 123', normalised text)`. Like
    the `pts` page: without the note calls, with what goes in braces (and without it in the
    second list: it is not in the printed book, `collate.ENTRE_LLAVES`) and without the editor's notes in
    parentheses (`pts.split_editorial`: «(p. 10,4 etc.)»). Empty where the PTS does not repeat the
    jātaka (`REFERS`) or carries the verse in the prose (`IN_PROSE`)."""
    from foureditions.sources import pts as pts
    if not _PTS_CACHE:
        _PTS_CACHE.update(pts_verses())
    con, sin, book = [], [], None
    for _, t, _, vol, pag in _PTS_CACHE.get(n) or []:
        book = PTS_BOOK[vol]
        citation = f'Ja {_ROMAN_NUMERALS[vol - 1]} {pag}'
        for lista, sl in ((con, False), (sin, True)):
            clean = pts.split_editorial(pts.clean(_NOT_VERSE.sub(' ', t), sin_llaves=sl))[0]
            lista.append((citation, pn.normalize(clean, 'pts', libro=book)))
    return con, sin, book


def pts_piece_labels(n: int) -> list:
    """GRETIL's label of each PTS verse of jātaka `n`, in the order of
    `pts_pieces` (`Ja_XXII.10(=547).785`): unique over the 6,517 verses
    (counted 2026-11-13), unlike the page citation, which several verses
    share. Used only for the word address (`collate.ADDRESS_SHEETS`)."""
    if not _PTS_CACHE:
        _PTS_CACHE.update(pts_verses())
    return [label for label, *_ in _PTS_CACHE.get(n) or []]


def piece_of_label(label: str):
    """`(jātaka, index)` of the PTS verse with GRETIL `label`, or None."""
    if not _PTS_CACHE:
        _PTS_CACHE.update(pts_verses())
    if not _LABEL_INDEX:
        for n, xs in _PTS_CACHE.items():
            for k, x in enumerate(xs):
                _LABEL_INDEX[x[0]] = (n, k)
    return _LABEL_INDEX.get(label)


_LABEL_INDEX: dict = {}


def printed_pts_verses(n: int) -> list:
    """`[(book, verse)]` of the PTS of jātaka `n` **without normalising**, cleaned as in
    `pts_pieces` (with what is in braces): from here `collate` reads the elision the PTS prints
    with an apostrophe (`collate.ELISION_IMPRESA`), which the normalised text no longer shows."""
    from foureditions.sources import pts as pts
    if not _PTS_CACHE:
        _PTS_CACHE.update(pts_verses())
    return [(PTS_BOOK[vol], pts.split_editorial(pts.clean(_NOT_VERSE.sub(' ', t)))[0])
            for _, t, _, vol, pag in _PTS_CACHE.get(n) or []]


# ---------------------------------------------------------------- Thai
def lines_se():
    """{jātaka: (file, [(line of the file, current `[N]`, normalised text)])}

    The item boundaries (`[N]`) are only in the raw lines (`se.lines_of`); each line comes out
    normalised by `pali_norm`, as the rule of leaving no raw Pāli outside the module commands."""
    out = {}
    with open(project_path('foureditions.tsv'), encoding='utf-8') as fh:
        rows = [r for r in csv.DictReader(fh, delimiter='\t') if r['book'] == 'Ja']
    for r in rows:
        r['se_loc'] = r['se_loc'] or SPANS_WITHOUT_TABLE.get(int(r['id'].split()[1]), '')
        if not r['se_loc']:
            continue
        fichero, _, span = r['se_loc'].partition(':')
        lo = int(span.split('-')[0])
        ls, item = [], ''
        for k, x in enumerate(se.lines_of(r['se_loc'])):
            x = x.strip()
            if (not x or x.startswith(('page number:', 'footnote:', '---'))
                    or re.search(r'jātakaṁ(\s+\S+\.)?\s*(\d+-)?$', x)):
                continue                        # pagination, apparatus, titles and colophons
            m = re.match(r'\[(\d+)\]\s*(.*)', x)
            if m:
                item, x = m.group(1), m.group(2)
            x = re.sub(r'\(pts\.[^)]*\)', ' ', x)
            if item:
                ls.append((lo + k, item, pn.normalize(x, 'se', fold_case=False)))
        out[int(r['id'].split()[1])] = (fichero, ls)
    return out


# ---------------------------------------------------------------- Sinhalese
#: the mūla of the Jātaka in the BJT, in the book's order
BJT_FILES = ('kn-jat', 'kn-jat-5', 'kn-jat-11', 'kn-jat-15', 'kn-jat-18', 'kn-jat-22',
                'kn-jat-22-6', 'kn-jat-22-10')
#: the BJT orders the Mahānipāta like the PTS (5 Khaṇḍahāla … 9 Ummagga): the VRI's jātakas in that order
BJT_ORDER = list(range(1, 538)) + [538, 539, 540, 541, 544, 543, 545, 546, 542, 547]
#: half-width of the band of the whole book's alignment, in verses
BJT_BAND = 200


def bjt_verses():
    """[(file, page, printed number, normalised text)] of the whole book, in order.

    A verse is a `gatha` entry, starting with its number («5. Kimagghati…»). The `gatha` without
    a number after a «tassuddānaṃ» are the vagga's index and stay out; another `gatha` without a number
    follows the previous verse. The entry comes in the edition's notation (`bjt.Entry`); here it is
    normalised with `pali_norm`, as `Page.text` does."""
    out, en_indice = [], False
    for f in BJT_FILES:
        for p in bjt.pages(f):
            for e in p.entries:
                if e.type != 'gatha':
                    if 'uddān' in e.text.lower():
                        en_indice = True
                    elif e.type == 'heading':
                        en_indice = False
                    continue
                m = re.match(r'\s*(\d+)\.\s*', e.text)
                t = pn.normalize(e.text[m.end():] if m else e.text, 'bjt', fold_case=False)
                if m:
                    en_indice = False
                    out.append([f, p.page_no, m.group(1), _clean(t)])
                elif not en_indice and out:
                    out[-1][3] += ' ' + _clean(t)
    return out


def pair_bjt(V):
    """{(jātaka, index of the verse in the VRI): (BJT verse, score)}, aligning the whole book."""
    keys, a = [], []
    for n in BJT_ORDER:
        for i, (ref, t, _) in enumerate(V.get(n, [])):
            keys.append((n, i))
            a.append(_verse('vri', len(a), ref, t))
    bs = bjt_verses()
    b = [_verse('bjt', j, x[2], x[3]) for j, x in enumerate(bs)]
    pairs = _analyzer()[1](a, b, banda=BJT_BAND)
    return {keys[pr.i]: (bs[pr.j], pr.puntos) for pr in pairs}, len(bs), len({pr.j for pr in pairs})


# ---------------------------------------------------------------- pairing
def _verse(ed, i, ref, t):
    return _analyzer()[2](edicion=ed, clave=f'{ed}{i}', referencia=ref, padas=[t])


COLUMNS = ('jataka', 'jataka_pts', 'verso_vri', 'parrafo_vri', 'verso_pts', 'numero_pts',
            'pagina_pts', 'puntuacion_pts', 'tramo_tailandes', 'item_tailandes', 'lineas_casadas',
            'puntuacion_tailandesa', 'verso_bjt', 'pagina_bjt', 'puntuacion_bjt', 'motivo', 'texto_vri')


def pair():
    V, P, T = vri_verses(), pts_verses(), lines_se()
    rows, figures = [], collections.Counter()
    por_bjt, n_bjt, bjt_used = pair_bjt(V)
    figures['BJT: versos'] = n_bjt
    figures['BJT: versos sin pareja en la VRI'] = n_bjt - bjt_used
    for n in range(1, 548):
        vs = V.get(n, [])
        a = [_verse('vri', i, ref, t) for i, (ref, t, _) in enumerate(vs)]
        figures['VRI: versos'] += len(a)
        # PTS: verse against verse
        pts, por_pts = P.get(n, []), {}
        b = [_verse('pts', j, x[0], x[1]) for j, x in enumerate(pts)]
        figures['PTS: versos'] += len(b)
        if a and b:
            pairs = _analyzer()[1](a, b)
            por_pts = {pr.i: (pr.j, pr.puntos) for pr in pairs}
            figures['PTS: versos sin pareja en la VRI'] += len(b) - len({pr.j for pr in pairs})
        # Thai: line against line
        fichero, lt = T.get(n, ('', []))
        la, owner = [], []
        for i, (_, _, lines) in enumerate(vs):
            for t in lines:
                la.append(_verse('vri', len(la), '', t))
                owner.append(i)
        b = [_verse('se', j, str(ln), t) for j, (ln, _, t) in enumerate(lt)]
        figures['tailandesa: líneas'] += len(b)
        por_se = collections.defaultdict(list)
        if la and b:
            pairs = _analyzer()[1](la, b, banda=LINE_BAND)
            for pr in pairs:
                por_se[owner[pr.i]].append((lt[pr.j], pr.puntos))
            figures['tailandesa: líneas sin pareja en la VRI'] += len(b) - len({pr.j for pr in pairs})
        for i, (ref, text, _) in enumerate(vs):
            f = dict(jataka=n, jataka_pts=VRI_TO_PTS.get(n, n), verso_vri=i + 1, parrafo_vri=ref,
                     texto_vri=text[:120])
            reasons = []
            if i in por_pts:
                j, s = por_pts[i]
                x = pts[j]
                f.update(verso_pts=x[0], numero_pts=x[2], pagina_pts=f'{x[3]}.{x[4]}',
                         puntuacion_pts=f'{s:.3f}')
                figures['PTS: versos de la VRI con pareja'] += 1
            else:
                if n in REFERS:
                    reasons.append(f'la PTS no lo repite: remite al {REFERS[n]}')
                elif n in IN_PROSE:
                    reasons.append('la PTS imprime el verso dentro de la prosa, sin marcarlo')
                elif not pts:
                    reasons.append('la PTS no marca versos en este jātaka')
                else:
                    reasons.append('sin verso de la PTS por encima del umbral')
                figures['PTS: versos de la VRI sin pareja'] += 1
            if por_se.get(i):
                xs = por_se[i]
                lns = [x[0][0] for x in xs]
                f.update(tramo_tailandes=f'{fichero}:{min(lns)}-{max(lns)}',
                         item_tailandes=xs[0][0][1], lineas_casadas=len(xs),
                         puntuacion_tailandesa=f'{sum(s for _, s in xs) / len(xs):.3f}')
                figures['tailandesa: versos de la VRI con pareja'] += 1
            else:
                reasons.append('sin tramo tailandés en la tabla' if not lt
                               else 'sin línea tailandesa por encima del umbral')
                figures['tailandesa: versos de la VRI sin pareja'] += 1
            if (n, i) in por_bjt:
                x, s = por_bjt[(n, i)]
                f.update(verso_bjt=x[2], pagina_bjt=f'{x[0]}:{x[1]}', puntuacion_bjt=f'{s:.3f}')
                figures['BJT: versos de la VRI con pareja'] += 1
            else:
                reasons.append('sin verso de la BJT por encima del umbral')
                figures['BJT: versos de la VRI sin pareja'] += 1
            f['motivo'] = '; '.join(reasons)
            rows.append(f)
    return rows, figures


def main():
    t0 = time.time()
    rows, figures = pair()
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter='\t', lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    figures = dict(sorted(figures.items()))
    figures['umbral'] = _analyzer()[0]
    with open(FIGURES, 'w', encoding='utf-8') as fh:
        json.dump(figures, fh, ensure_ascii=False, indent=1)
        fh.write('\n')
    print(json.dumps(figures, ensure_ascii=False, indent=1))
    print(f'{len(rows)} filas en {os.path.relpath(OUTPUT, ROOT)}; {time.time() - t0:.0f} s')


def _run_as_main():
    if '--capa' in sys.argv:
        with open(LAYER, 'w', encoding='utf-8') as fh:
            json.dump({'fecha': '2026-10-29', 'origen': 'emparejar_ja.TRAMOS_SIN_TABLA, VRI_SIN_TABLA, BJT_SIN_TABLA',
                       'filas': layer()}, fh, ensure_ascii=False, indent=1)
            fh.write('\n')
        print(f'{len(layer())} filas en {os.path.relpath(LAYER, ROOT)}')
    else:
        main()


if __name__ == '__main__':
    _run_as_main()
