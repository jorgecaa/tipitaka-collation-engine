#!/usr/bin/env python3
"""referencias — the table of page equivalences of the five editions (the «rosetta stone»).

Design in `PLAN-referencias.md` (redesign of 2026-10-25). One row for each point of the VRI's text
where some edition starts a page, plus one row for each start of a unit. Each row
gives, for that point, the current page in Be (the VRI), Ee (PTS), Se (Thai) and Ce
(Sinhalese) and the segment of the Ms (Mahāsaṅgīti), each in its native notation.

**The VRI is the master.** The cuts come from a single pass over the collated XML
(`colacionada.walk`: each word with the `<pb>` marks current at it), not from the pages
`vri.py` gives: each edition normalises the text on its own and the lengths do not match
(phase 1). Be, Ee and Se are the VRI's marks, even if the text of the PTS or of the Thai
starts the page elsewhere. Ce and Ms have no marks in the VRI and are sited by aligning their
text with the VRI's, unit by unit.

**Ce: exact or empty, never guessed.** A unit is only aligned if its stretch of the Sinhalese
passes the gate of `medir_paginas_bjt.check` (it shares half the vocabulary with the VRI and
more than the neighbours). Inside, a word carries a page only if the two routes (words and
letters) agree; in units of more than `LETTERS_M4` letters there is only one route and the row says so.
Where it cannot be done, the cell goes empty with its reason. If the page changes between two
known words but there are others in between without data, the cut is put at the second and the row says «corte
entre la palabra N y la M».

    python3 referencias.py --archivo s0201m --unidad "MN 22"     # one unit, to the screen
    python3 referencias.py --archivo s0201m -o salida.csv        # one file
    python3 referencias.py --todos [-o salida.csv]               # the 27 (phase 4)
"""
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
import bisect
import collections
import csv
import difflib
import json
import os
import re
import sys
import unicodedata

ROOT = workspace_root()
pass  # Package imports do not depend on the workspace directory.

from foureditions.sources import bjt as bjt                                    # noqa: E402
from foureditions.apparatus import collated as cl                      # noqa: E402
from foureditions.alignment import collate as co                          # noqa: E402
from foureditions.alignment import page_locations as m                 # noqa: E402
from foureditions.sources import ms as ms                                     # noqa: E402
from foureditions.verification import verify as v                          # noqa: E402
from foureditions.sources import vri as vri                                    # noqa: E402
from foureditions.alignment import verses as versos                                 # noqa: E402

#: the rest of the Khuddaka (without collated XML: its marks are read from the VRI's original).
#: `s0518m` (Milindapañha), `s0519m` (Nettippakaraṇa) and `s0520m` (Peṭakopadesa): the master table
#: anchors them to no paragraph, so they only give page rows.
UNCOLLATED_KHUDDAKA = ('s0503m', 's0504m', 's0506m', 's0507m', 's0510m1', 's0510m2', 's0511m',
                           's0512m', 's0513m', 's0514m', 's0515m', 's0516m', 's0517m', 's0518m',
                           's0519m', 's0520m')

OUTPUT = project_path('tipitaka-collated', 'referencias-paginas.csv')

COLUMNS = ['Archivo VRI', 'Unidad', 'Estado de la unidad', 'Párrafo VRI', 'Palabra nº',
            'Empieza con', 'Aquí empieza',
            'Be', 'Be nativa', 'Ee', 'Ee nativa', 'Se', 'Se nativa',
            'Ce', 'Ce nativa', 'Ms',
            'Verso Be', 'Verso Ee', 'Verso Se', 'Verso Ce', 'Verso Ms', 'Verso, confianza',
            'Verso, aviso',
            'Cingalesa, aviso', 'Ms, aviso', 'Avisos de medida']

# How each tradition cites, by book (approved by Jorge, 2026-10-25, E8). The PTS writes the
# volume in lower-case Roman numerals (`M i 130`); the Thai in capitals (`M I 261`). In the
# Khuddaka the VRI's marks carry no volume (0) and each book is cited by its name.
PTS = {'s01': 'D', 's02': 'M', 's03': 'S', 's04': 'A', 's0501': 'Khp', 's0502': 'Dhp',
       's0503': 'Ud', 's0504': 'It', 's0505': 'Sn', 's0506': 'Vv', 's0507': 'Pv', 's0508': 'Th',
       's0509': 'Thī', 's0510': 'Ap', 's0511': 'Bv', 's0512': 'Cp', 's0513': 'Ja', 's0514': 'Ja',
       's0515': 'Nidd I', 's0516': 'Nidd II', 's0517': 'Ps', 's0518': 'Mil', 's0519': 'Nett',
       's0520': 'Pet'}
THAI = {'s01': 'D', 's02': 'M', 's03': 'S', 's04': 'A', 's0501': 'Khu I', 's0502': 'Khu I',
              's0503': 'Khu I', 's0504': 'Khu I', 's0505': 'Khu I', 's0506': 'Vv', 's0507': 'Pv',
              's0508': 'Thag', 's0509': 'Thīg', 's0510': 'Ap', 's0511': 'Bv', 's0512': 'Cp',
              's0513': 'Ja', 's0514': 'Ja', 's0515': 'Nidd I', 's0516': 'Nidd II', 's0517': 'Ps',
              's0518': 'Mil', 's0519': 'Nett', 's0520': 'Pet'}
_KN = tuple(k for k in PTS if len(k) == 5)
# The PTS numbers continuously the pages of the two parts of the Apadāna and of the Mahāniddesa (1–615, 1–510)
# even though the VRI gives them volume 1 and 2: only the page is cited.
CONTINUES = ('s0510', 's0515')
_UNIT = re.compile(r'<note type="collation-unit"[^>]*>')
_NOTE = re.compile(r'<note type="collation"[^>]*>')
_ATTRIBUTE = re.compile(r'([\w-]+)="([^"]*)"')
_PARAGRAPH = re.compile(r'<p\b[^>]*?\bn="([^"]+)"')


def _book(file: str) -> str:
    return file[:5] if file[:5] in _KN else file[:3]


def _roman_numeral(n: int) -> str:
    out = ''
    for v_, s in ((10, 'x'), (9, 'ix'), (5, 'v'), (4, 'iv'), (1, 'i')):
        while n >= v_:
            out, n = out + s, n - v_
    return out


def _mark(s: str):
    """'1.0182' → (1, 182)."""
    mm = re.fullmatch(r'(\d+)\.(\d+)', s or '')
    return (int(mm.group(1)), int(mm.group(2))) if mm else None


def _page(mark) -> str:
    return f'{mark[0]}.{mark[1]}' if mark else ''


def _pts_native(file: str, mark) -> str:
    if not mark:
        return ''
    ab = PTS[_book(file)]
    if mark[0] == 0 or file[:5] in CONTINUES:
        return f'{ab} {mark[1]}'
    return f'{ab} {_roman_numeral(mark[0])} {mark[1]}'


def _se_native(file: str, mark) -> str:
    if not mark:
        return ''
    ab = THAI[_book(file)]
    return f'{ab} {mark[1]}' if mark[0] == 0 else f'{ab} {_roman_numeral(mark[0]).upper()} {mark[1]}'


# ───────────────────────────────────────────────────────── the VRI's text, unit by unit
def _attributes(label: str) -> dict:
    return dict(_ATTRIBUTE.findall(label))


def _raw(file: str) -> str:
    """The text of the VRI file: the collated one if there is one (it carries our notes, which do not
    change the words) and if not, the original of `vri-xml/`."""
    from foureditions.apparatus import xml_notes
    if os.path.exists(os.path.join(xml_notes.XML, file + '.mul.xml')):
        return v._index(file)[3]
    return vri.crudo(file)


START_K = 10               # consecutive words that must match
HEADING_START = 80      # words with which the Ms may open the unit before the text matches
WINDOW_START = 1500       # words from the start of the Burmese page where it is searched


def _start_by_ms(sc: str, pal: list, w0: int):
    """The VRI word where a unit the table gives only by page starts, or None.

    The first `START_K` words of the unit's text in the Mahāsaṅgīti (by its
    SuttaCentral id) are searched, as an exact sequence, in the VRI from the start of the
    Burmese page `w0`. It is only taken as good when (1) what the Ms carries before that window
    —its header— is also in the VRI just before, and (2) the window appears only once
    in `WINDOW_START` words (a repeated formula sites nothing). Measured against units
    whose start is known by their paragraph (`medir_inicio_ms.py`): 1,202 hits, 0 misses.
    If the Ms's header is not in the VRI (`atha … vakkhati`, titles of another form), it is known
    where the text starts but not the unit, and nothing is given."""
    ids = ms.of_unit(sc) if sc and w0 is not None else []
    if not ids:
        return None
    M = []
    for f in ids:
        for segment_id, t in ms.segments(f, con_rotulos=True):
            # a heading with which the section OPENS (`vv33:1.0.1`, «1. Vatthuttamadāyikāvimānavatthu»)
            # is not the start of the text: the VRI prints it before the paragraph, and the unit starts
            # at the paragraph (2026-10-31; Vv 33 gave the heading's word, one earlier)
            if not M and '0' in segment_id.partition(':')[2].split('.'):
                continue
            M += co._for_collation(t).lower().split()
    K = START_K
    for t in range(0, min(HEADING_START, len(M) - K) + 1):
        c = [i for i in range(max(t, w0), min(len(pal) - K, w0 + WINDOW_START))
             if pal[i:i + K] == M[t:t + K]]
        if c:
            ok = len(c) == 1 and (t == 0 or pal[c[0] - t:c[0]] == M[:t])
            return c[0] - t if ok else None
    return None


def _table_units(file: str, raw: str, flow: list) -> list:
    """The units of a file that is not collated, in the table's order (which is the
    file's). One citing its paragraph starts at the first `<p n=…>` with that number following the
    previous one (numbers repeat per section in the Jātaka and the Apadāna). One that does not cite it
    (the table carries only pages) starts at the first word of the Burmese page the table
    gives it, and the row warns of it: inside that page it is not known where it starts. If a unit does not
    advance with respect to the previous one, it opens no row (counted in `unidades sin sitio`)."""
    inis = [x[1] for x in flow]
    position = [(mm.start(), mm.group(1)) for mm in _PARAGRAPH.finditer(raw)]
    out, k, ultima = [], 0, -1
    for u in _TABLE().values():
        c = u.get('cst') or {}
        if c.get('file') != file:
            continue
        por_pagina = por_ms = False
        if c.get('paragraph'):
            # the first with that number that advances: in the Buddhavaṃsa the 29 rows cite the «1» of
            # their chapter (2026-10-29), and the same number again is the next chapter
            j = next((q for q in range(k, len(position)) if position[q][1] == str(c['paragraph'])
                      and bisect.bisect_left(inis, position[q][0]) > ultima), None)
            if j is None:
                continue
            k, w = j, bisect.bisect_left(inis, position[j][0])
        else:
            mb = ((c.get('pages') or {}).get('myanmar') or {})
            mark = (mb.get('volume'), mb.get('page')) if mb else None
            w = next((i for i in range(max(ultima + 1, 0), len(flow))
                      if mark and _mark(flow[i][3].get('M')) == mark), None)
            if w is None:
                continue
            por_pagina = True
            # inside that page, the Mahāsaṅgīti's text says where the unit starts
            w_ms = _start_by_ms((u.get('sc') or {}).get('id'), [x[0].lower() for x in flow], w)
            if w_ms is not None and w_ms > ultima:
                w, por_pagina, por_ms = w_ms, False, True
        if w <= ultima:
            continue
        ultima = w
        out.append(dict(id=u['id'], estado='quarantine' if 'quarantine' in u.get('flags', [])
                        else 'catastro', palabra=w, parrafo=str(c.get('paragraph') or ''),
                        por_pagina=por_pagina, por_ms=por_ms))
    return out


def _units(raw: str, inis: list) -> list:
    """The file's units, in order: id, state and the word where they start."""
    out = []
    for mm in _UNIT.finditer(raw):
        a = _attributes(mm.group(0))
        out.append(dict(id=a.get('unit', ''), estado=a.get('status', ''),
                        palabra=bisect.bisect_left(inis, mm.start()),
                        parrafo=(a.get('Be', '').split(':') + [''])[1]))
    return out


# ───────────────────────────────────────────────────────── the Sinhalese
def _bjt_label(node) -> str:
    """The numbering the Sinhalese itself prints in the sutta's entry (`mn 1. 3. 2.`)."""
    if node == _SNP_ENTRY_518:
        return 'kn-snp-5 [dentro de 5. 16.]'     # without its own title in the Sinhalese
    try:
        e = bjt._pages(node[2])[node[3]].entries[node[4]].text or ''
    except (KeyError, IndexError, TypeError):
        return ''
    work = node[2] if node[2].startswith('kn-') else node[2].split('-')[0]
    return f'{work} {e.strip()}'.strip()


def ce_native(label: str, fichero: str) -> str:
    """The Sinhalese notation for a unit, without ambiguity. In the Majjhima, the Saṃyutta
    and the Aṅguttara the entry carries its hierarchy (`mn 1. 3. 2.`); in the Dīgha only the number
    inside the book (`dn 3.`, which repeats in three books), and then the file is added."""
    if label and len(re.findall(r'\d+', label)) == 1 and fichero:
        return f'{label} [{fichero}]'
    return label


def khuddaka_nodes(ud: dict):
    """(node, next, where it comes from) of a Khuddaka unit, by the Sinhalese's own
    index (`bjt-tree.json`). `m.nodos` does not find them: it searches by `enlace_bjt` (which does not
    know these books except Thag) or by the master table's `bjt_id` label, which in
    these books is missing or belongs to another book (Snp: `iti 3. 5. 10.`). Here each unit is a leaf
    or a group of leaves of the index: Khp `kn-khp-N`; Dhp `kn-dhp-N` (one vagga per unit, in
    order; N is that of its label `dhp N.`); Thig `kn-thig-N-M`; Snp the leaf left by
    `revision-bjt/localizaciones.json` on siting the unit by the index (Snp 5.17–5.19 are not there:
    the Sinhalese prints them inside another unit)."""
    unit_id, book = ud['id'], ud.get('book')
    key = None
    if book == 'Khp':
        key = 'kn-khp-' + unit_id.split()[1]
    elif book == 'Dhp':
        n = re.match(r'dhp (\d+)\.', (ud.get('bjt') or {}).get('id', ''))
        key = f'kn-dhp-{n.group(1)}' if n else None
    elif book == 'Thig':
        # a duplicated row (the table repeats the poem with the Thai numbering) uses the canonical's node
        canon = next((f.split(':', 1)[1] for f in ud.get('flags', []) if f.startswith('duplicada:')), unit_id)
        key = 'kn-thig-' + canon.split()[1].replace('.', '-')
    elif book == 'Snp':
        key = _snp_locations().get(unit_id)
        if not key and unit_id in _SNP_INSIDE:
            return _snp_inside(unit_id)
    elif book in BY_TITLE:
        key = keys_by_title(BY_TITLE[book]).get(unit_id)
    if not key:
        return None, None, None
    node, sig = m._by_label(key)
    if unit_id == 'Ps 1.1' and key == 'kn-ps-1-1':
        # node `kn-ps-1-1` starts at the Mātikā (`…-0`), which the VRI separates as Ps 1.0:
        # this unit starts at the first numbered section and ends where the node ends
        node = m._by_label('kn-ps-1-1-1')[0]
    return (node, sig, 'índice de la cingalesa') if node else (None, None, None)


# Khuddaka works `m.nodos` does not site: the unit is paired with a node of the
# Sinhalese's index by the title (the table's units and the index's entries carry the same
# name, written with other conventions), in order and without going back. What is paired this way
# then goes through the same bar as everything (`m.comprueba`): the title proposes, the text decides.
BY_TITLE = {'Pv': 'kn-pv', 'Tha-ap': 'kn-ap', 'Thī-ap': 'kn-ap', 'Bv': 'kn-bv', 'Cp': 'kn-cp',
              'Nidd I': 'kn-mn', 'Nidd II': 'kn-nc', 'Ps': 'kn-ps'}
TITLE_THRESHOLD = 0.8
# Units the title does not site well and that were read by hand (2026-10-25), one by one: the
# start of the VRI against that of the Sinhalese entry, and the text bar
# (`m.comprueba`: own overlap against that of the best neighbour).
#  Thī-ap 29 and 30: the title paired 29 with `3-10`; the VRI of 29 starts «kappe ca satasahasse
#    caturo ca asaṅkhiye» = `3-9` «1029. Kappe ca satasahasse…» (0.79 against 0.42), and that of 30
#    «aṭṭhārasasahassāni bhikkhunī sakyasambhavā» = `3-10` «1044. Aṭṭhārasasahassāni…» (0.81 against 0.13).
#  Tha-ap 562 and 563 (Upavāna, Raṭṭhapāla): the Sinhalese does not carry them in the Yasavagga; its note
#    on page 416 of `kn-ap-1-53` says they already appear in the second and third vagga of the first
#    part: Upavāna `1-3-2` (0.79 against 0.22) and Raṭṭhapāla `1-2-8` (0.84 against 0.21).
KEYS_BY_HAND = {'Thī-ap 29': 'kn-ap-2-3-9', 'Thī-ap 30': 'kn-ap-2-3-10',
                 'Tha-ap 562': 'kn-ap-1-3-2', 'Tha-ap 563': 'kn-ap-1-2-8'}
LEVEL_ORDER = 1   # at the same first leaf, the child before the parent (Ps 1.0 Mātikā precedes Ps 1.1)
_TITLE_KEYS = {}


def _t(s: str) -> str:
    """The title reduced to its letters without marks, without numbers and without repeated letters."""
    s = unicodedata.normalize('NFD', (s or '').lower())
    s = ''.join(c for c in s if c.isalpha() and not unicodedata.combining(c))
    return re.sub(r'(.)\1+', r'\1', s)


def keys_by_title(prefix: str) -> dict:
    """{unit id: index key} for the units whose book hangs from `prefijo`."""
    if prefix in _TITLE_KEYS:
        return _TITLE_KEYS[prefix]
    from foureditions.sources import pali_script as pali_script
    tree = bjt.tree()
    sheets = [k for k, _ in m._sheets_of('kn')]
    first = {}
    for k in tree:
        if k == prefix or k.startswith(prefix + '-'):
            i = next((j for j, h in enumerate(sheets) if h == k or h.startswith(k + '-')), None)
            if i is not None and k != prefix:
                first[k] = i
    nodes_ = sorted(first, key=lambda k: (first[k], tree[k][1] * LEVEL_ORDER))
    nom = [_t(pali_script.to_roman(tree[k][0])) for k in nodes_]
    books = [b for b, pre in BY_TITLE.items() if pre == prefix]
    us = [u for u in _TABLE().values() if u['book'] in books]
    tit = [_t(u.get('title') or '') for u in us]
    n, M = len(us), len(nodes_)
    def parecido(x, y):
        # the table's title and the index's usually differ in a final word
        # (`paṭhamaṃ`, `niddeso`): each is also compared with the start of the other
        if not x or not y:
            return 0.0
        r = lambda p_, q_: difflib.SequenceMatcher(None, p_, q_).ratio()
        return max(r(x, y), r(x[:len(y) + 2], y), r(x, y[:len(x) + 2]))
    similarity = [[parecido(tit[i], nom[j]) for j in range(M)] for i in range(n)]
    # monotonic alignment: best sum of similarities, only those reaching the threshold count
    dp = [[0.0] * (M + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(M - 1, -1, -1):
            c = similarity[i][j] if similarity[i][j] >= TITLE_THRESHOLD else -1
            dp[i][j] = max(dp[i + 1][j], dp[i][j + 1], (dp[i + 1][j + 1] + c) if c > 0 else 0)
    out, i, j = {}, 0, 0
    while i < n and j < M:
        c = similarity[i][j] if similarity[i][j] >= TITLE_THRESHOLD else -1
        if c > 0 and dp[i][j] == dp[i + 1][j + 1] + c:
            out[us[i]['id']] = nodes_[j]
            i, j = i + 1, j + 1
        elif dp[i][j] == dp[i + 1][j]:
            i += 1
        else:
            j += 1
    out.update(_fill_gaps(out, us, nodes_, tree))
    out.update({i: k for i, k in KEYS_BY_HAND.items() if i in {u['id'] for u in us}})
    _TITLE_KEYS[prefix] = out
    return out


def _fill_gaps(out: dict, us: list, nodes_: list, tree: dict) -> dict:
    """Units the title did not pair but that lie between two paired ones, with as many nodes
    of the index between both (of the paired ones' level) as unpaired units: they go in
    order, one by one. It is only a proposal: it then goes through the same text bar as everything
    (`m.comprueba`). If nodes are left over or missing nothing is proposed."""
    if not out:
        return {}
    levels = collections.Counter(tree[k][1] for k in out.values())
    level = levels.most_common(1)[0][0]
    position = {k: j for j, k in enumerate(nodes_)}
    new, i, n = {}, 0, len(us)
    while i < n:
        if us[i]['id'] in out:
            i += 1
            continue
        j0 = i
        while i < n and us[i]['id'] not in out:
            i += 1
        ant = out.get(us[j0 - 1]['id']) if j0 > 0 else None
        sig = out.get(us[i]['id']) if i < n else None
        desde = position[ant] + 1 if ant else 0
        hasta = position[sig] if sig else len(nodes_)
        free = [k for k in nodes_[desde:hasta] if tree[k][1] == level]
        sin = us[j0:i]
        if len(free) == len(sin):
            for u, k in zip(sin, free):
                new[u['id']] = k
    return new


_TABLE_CACHE = {}


def _TABLE() -> dict:
    if not _TABLE_CACHE:
        for u in json.load(open(project_path('foureditions.json'), encoding='utf-8')):
            _TABLE_CACHE[u['id']] = u
    return _TABLE_CACHE


_SNP = None


# Snp 5.17–5.19: the Sinhalese prints them inside the Piṅgiyasuttaṃ (`kn-snp-5-16`) and the
# Pārāyanānugītigāthā (`kn-snp-5-17`), without a leaf of their own in its index. Pages given by Jorge
# (`revision-snp/decisiones.json`: 344, 346, 348). 5.17 = from the Piṅgiyasuttaṃ to its
# colophon inclusive; 5.18 starts at entry 3 of page 346 («Idamavoca bhagavā…», the
# first of the body after the colophon; the VRI's title «Pārāyanatthutigāthā» is not in the
# Sinhalese); 5.19 = the leaf `kn-snp-5-17`. The text bar decides all the same.
_SNP_INSIDE = ('Snp 5.17', 'Snp 5.18', 'Snp 5.19')
_SNP_ENTRY_518 = ('', 1, 'kn-snp-5', 346, 3)


def _snp_inside(unit_id: str):
    n16, _ = m._by_label('kn-snp-5-16')
    n17, s17 = m._by_label('kn-snp-5-17')
    if not (n16 and n17):
        return None, None, None
    node, sig = {'Snp 5.17': (n16, _SNP_ENTRY_518), 'Snp 5.18': (_SNP_ENTRY_518, n17),
                 'Snp 5.19': (n17, s17)}[unit_id]
    return node, sig, 'páginas dadas por Jorge'


def _snp_locations() -> dict:
    global _SNP
    if _SNP is None:
        path = project_path('revision-bjt', 'localizaciones.json')
        with open(path, encoding='utf-8') as fh:
            _SNP = {k: x['hoja'] for k, x in json.load(fh)['localizaciones'].items()}
    return _SNP


# Units whose text the bar does not take as good and that were checked by reading (2026-10-25).
#  Snp 5.19: the Sinhalese carries its first 222 words (181 of 226 equal to the VRI, which has 431)
#    and not the end of the unit —the vagga's colophon, uddāna and closing verses, 209 words—; the
#    book's uddāna is in `kn-snp` p. 66 and the colophon in `kn-snp-5` p. 352. Overlap 0.43 because of that.
CHECKED_BY_HAND = ('Snp 5.19',)


_CE_DECISION = None


def _ce_decisions() -> dict:
    """The leaves Jorge sited by hand in `/ce-hojas` (`revision-ce/hojas-decisiones.json`)."""
    global _CE_DECISION
    if _CE_DECISION is None:
        path = project_path('revision-ce', 'hojas-decisiones.json')
        try:
            with open(path, encoding='utf-8') as fh:
                _CE_DECISION = json.load(fh)['decisiones']
        except OSError:
            _CE_DECISION = {}
    return _CE_DECISION


#: **Tie-break by the title** (C1, Jorge, 2026-10-26: "instead of declaring a tie, use another kind of datum
#: to break the tie"). When a neighbouring leaf of the Sinhalese's index resembles the unit as much as the
#: proposed one, the body of the text does not decide (series of nearly identical suttas). The title —the table's against
#: the leaf's name in the index— is a datum that is not the body. The proposed leaf is accepted only if its
#: name resembles the title at least `FLOOR_TITLE` and beats each neighbour by `MARGIN_TITLE`. Measured
#: (`medir_c1.py`, SN and AN): over 2,024 calls the text already said «good» with a margin, it chooses its own
#: in 1,328 and a neighbour in 0; with the previous unit's title (control) its own comes out in 6.
FLOOR_TITLE = 0.9
MARGIN_TITLE = 0.08


def _title_similarity(x: str, y: str) -> float:
    if not x or not y:
        return 0.0
    r = lambda p_, q_: difflib.SequenceMatcher(None, p_, q_).ratio()
    return max(r(x, y), r(x[:len(y) + 2], y), r(x, y[:len(x) + 2]))


def title_breaks_tie(title: str, node, sig) -> tuple:
    """('propia'|'anterior'|'siguiente'|'sin decidir', points of each leaf) between the proposed leaf and
    its two neighbours in the index, by the title."""
    from foureditions.sources import pali_script as pali_script
    t = _t(title or '')
    cs = [('propia', node)]
    for a, b in m._neighbors(node, sig):
        cs.append(('anterior' if b == node else 'siguiente', a))
    pts = {}
    for role, n_ in cs:
        try:
            pts[role] = _title_similarity(t, _t(pali_script.to_roman(n_[0])))
        except Exception:
            pts[role] = 0.0
    best = max(pts, key=pts.get)
    if pts[best] >= FLOOR_TITLE and all(pts[best] - v_ >= MARGIN_TITLE
                                          for r_, v_ in pts.items() if r_ != best):
        return best, pts
    return 'sin decidir', pts


def unit_sinhala_text(ud: dict, vri: list) -> dict:
    """For each word of `vri` (in letters): `page` (int or None), `warning`, `silent`.

    It also returns the unit's `fichero` and `label`. See the module's docstring.
    """
    n = len(vri)
    empty = lambda motivo: dict(pagina=[None] * n, aviso=[motivo] * n, calla=[False] * n,
                                fichero='', etiqueta='')
    if ud is None:
        return empty('sin dato: la unidad no está en la tabla maestra')
    decision = _ce_decisions().get(ud['id'])         # what Jorge sited by hand (`/ce-hojas`)
    if decision and decision.get('estado') == 'ausente':
        return empty('sin dato: la cingalesa no trae la unidad (decisión de Jorge)')
    node, sig, _ = m.nodes(ud)
    if not node:
        node, sig, _ = khuddaka_nodes(ud)
    if decision and decision.get('estado') == 'hoja':
        node, sig = m._by_label(decision['hoja'])
    if not node:
        return empty('sin dato: la unidad no tiene lugar en el índice de la cingalesa')
    state, _, _ = m.check(vri, node, sig)
    if ud['id'] in CHECKED_BY_HAND or (decision and decision.get('estado') == 'hoja'):
        state = 'bueno'
    tie_break = ''
    if state == 'un vecino empata o gana':
        who, _ = title_breaks_tie(ud.get('title'), node, sig)
        if who == 'propia':
            state, tie_break = 'bueno', 'desempatada por el título (una hoja vecina empataba por el texto)'
        elif who in ('anterior', 'siguiente'):
            return empty(f'sin dato: un vecino empata o gana; el título apunta a la hoja {who} del índice')
    if state != 'bueno':
        return empty(f'sin dato: tramo no comprobado ({state})')
    span = m.entradas(node, sig)
    p5, l5 = m.by_words(vri, span, leidas=True)
    two = sum(map(len, vri)) <= m.LETTERS_M4
    p4, l4 = m.by_letters(vri, span, leidas=True) if two else (None, None)
    # The unit starts on the page the index gives; the words before the first that is
    # read carry that page if the first read is on it (if it is further ahead, the
    # Sinhalese may have changed page in between and it is not known). First only the Khuddaka
    # (`kn-*`); C2 (Jorge, 2026-10-26: "I like your idea, implement it") extends it to all the
    # books, that is, to the Saṃyutta and the Aṅguttara.
    first = next((p for p in p5 if p is not None), None)
    anchor = node[3] if first == node[3] else None
    page, warning, silent = [], [], []
    for i in range(n):
        if p5[i] is None and anchor is not None and all(x is None for x in p5[:i + 1]):
            page.append(anchor); warning.append('inicio de la unidad: página del índice de la cingalesa')
            silent.append(False)
        elif p5[i] is None:
            page.append(None); warning.append('sin dato: antes de la primera palabra que lee')
            silent.append(False)
        elif p4 is not None and p4[i] != p5[i]:
            page.append(None); warning.append('sin dato: los dos caminos discrepan')
            silent.append(False)
        else:
            page.append(p5[i])
            warning.append(tie_break or ('' if p4 is not None else 'un solo camino (unidad larga)'))
            silent.append(not l5[i] and (l4 is None or not l4[i]))
    return dict(pagina=page, aviso=warning, calla=silent, fichero=node[2],
                etiqueta=_bjt_label(node))


def _complete(pagina: list):
    """For each word without a page: that of the previous known word if it is the same as that of
    the next (then the Sinhalese cannot have changed page between the two);
    if not, None. Returns (pages, index of the previous known one, of the next)."""
    n = len(pagina)
    ant, sig = [None] * n, [None] * n
    ult = None
    for i in range(n):
        if pagina[i] is not None:
            ult = i
        ant[i] = ult
    ult = None
    for i in range(n - 1, -1, -1):
        if pagina[i] is not None:
            ult = i
        sig[i] = ult
    out = []
    for i in range(n):
        if pagina[i] is not None:
            out.append(pagina[i])
        elif ant[i] is not None and sig[i] is not None and pagina[ant[i]] == pagina[sig[i]]:
            out.append(pagina[ant[i]])
        else:
            out.append(None)
    return out, ant, sig


# ───────────────────────────────────────────────────────── the Mahāsaṅgīti
def unit_segments(sc: str, words: list):
    """For each VRI word (already normalised), (segment, matched). Aligned word by word
    with the Ms's text; the word that does not match carries the segment of the last that matched."""
    return _align_ms(ms.of_unit(sc), words)


#: VRI files without units in the master table (Milindapañha, Nettippakaraṇa,
#: Peṭakopadesa): the Ms is aligned against the whole file, with its book's files in order.
MS_OF_FILE = {'s0518m': r'mil[\d.]+', 's0519m': r'ne\d+', 's0520m': r'pe\d+'}


def file_ms_ids(file: str) -> list:
    patron = re.compile(MS_OF_FILE[file] + '$')
    ids = [k for k in ms.archivos() if patron.match(k)]
    return sorted(ids, key=lambda k: [int(x) for x in re.findall(r'\d+', k)])


def _align_ms(ids: list, words: list):
    segs = []
    for f in ids:
        segs += ms.segments(f, con_rotulos=True)
    if not segs:
        return None
    T, dueño = [], []
    for s, t in segs:
        w = co._for_collation(t).lower().split()
        T += w
        dueño += [s] * len(w)
    out = [None] * len(words)
    for a, b, n in difflib.SequenceMatcher(None, [x.lower() for x in words], T,
                                           autojunk=False).get_matching_blocks():
        for k in range(n):
            out[a + k] = dueño[b + k]
    casó = [x is not None for x in out]
    ult = None
    for i, x in enumerate(out):
        if x is None:
            out[i] = ult
        else:
            ult = x
    return list(zip(out, casó))


# ───────────────────────────────────────────────────────── one table per file
def construye(file: str, only: set = None, fast: bool = False) -> tuple:
    """(rows, checks) of the file. With `solo` (unit ids), Ce and Ms are computed only
    for them and only their rows come out. With `fast` neither Ce nor Ms is computed (seconds instead
    of minutes): it serves to check Be, Ee and Se. The checks of Be, Ee and Se are done
    over the whole file in any case."""
    raw = _raw(file)
    flow = cl.walk(raw)
    pal = [x[0] for x in flow]
    inis = [x[1] for x in flow]
    pags = [x[3] for x in flow]
    n = len(flow)
    paragraphs = [(mm.start(), mm.group(1)) for mm in _PARAGRAPH.finditer(raw)]
    position_p = [p for p, _ in paragraphs]
    units = _units(raw, inis)
    if not units:
        units = _table_units(file, raw, flow)
    table = {u['id']: u for u in json.load(open(project_path('foureditions.json'),
                                                encoding='utf-8'))}
    # which unit each word belongs to
    empieza = [u['palabra'] for u in units]
    unidad_de = [None] * n
    for j, u in enumerate(units):
        end = empieza[j + 1] if j + 1 < len(units) else n
        for i in range(u['palabra'], end):
            unidad_de[i] = j

    # ---- Ce and Ms, unit by unit
    ce = {}
    mss = {}
    for j, u in enumerate(units):
        if fast or (only is not None and u['id'] not in only):
            continue
        end = empieza[j + 1] if j + 1 < len(units) else n
        ws = pal[u['palabra']:end]
        ud = table.get(u['id'])
        c = unit_sinhala_text(ud, [v.letters(w) for w in ws])
        pc, ant, sig = _complete(c['pagina'])
        c.update(completa=pc, ant=ant, sig=sig)
        ce[j] = c
        sc = ((ud or {}).get('sc') or {}).get('id')
        mss[j] = unit_segments(sc, ws) if sc else None

    # ---- the Ms of a file without units: against the whole file
    ms_file = None
    if file in MS_OF_FILE and not fast and only is None:
        ms_file = _align_ms(file_ms_ids(file), pal)

    # ---- the verses (only Dhp, Snp, Thag and Thī): a VRI mark opens each one
    verso_en = {}      # word → cells of the verse starting there
    if file in versos.SOURCES:
        marks = versos.verse_marks(raw)
        pairs, _ = versos.pair(file, marks)
        for (position, num), f in zip(marks, pairs):
            i = bisect.bisect_left(inis, position)
            if i < n:
                verso_en[i] = versos.celdas(file, num, f) if f else \
                    {'Verso Be': num, 'Verso, aviso': 'sin fila en la tabla de versos'}
    verso_de = [None] * n
    ult = None
    for i in range(n):
        if i in verso_en:
            ult = i
        elif unidad_de[i] != unidad_de[ult if ult is not None else i]:
            ult = None          # another unit: it is no longer the same verse
        verso_de[i] = ult

    # ---- the cut points
    cuts = {0: {'inicio del archivo'}}
    for i in verso_en:
        cuts.setdefault(i, set()).add('verso')
    prev = {}
    for i in range(n):
        for ed, nom in (('V', 'Be'), ('P', 'Ee'), ('T', 'Se')):
            if pags[i].get(ed) != prev.get(ed):
                cuts.setdefault(i, set()).add(nom)
        prev = pags[i]
    for u in units:
        cuts.setdefault(u['palabra'], set()).add(
            'inicio de unidad (por página, sin párrafo)' if u.get('por_pagina')
            else 'inicio de unidad (palabra exacta, por el texto del Mahāsaṅgīti)' if u.get('por_ms')
            else 'inicio de unidad')
    entre = {}
    for j, c in ce.items():
        u = units[j]
        last_i = last_p = None
        for k, p in enumerate(c['pagina']):
            if p is None:
                continue
            if last_p is not None and p != last_p:
                i = u['palabra'] + k
                cuts.setdefault(i, set()).add('Ce')
                if k - last_i > 1:
                    entre[i] = (last_i, k)
            last_i, last_p = k, p

    # ---- the rows
    rows = []
    for i in sorted(cuts):
        j = unidad_de[i]
        if only is not None and (j is None or units[j]['id'] not in only):
            continue
        u = units[j] if j is not None else None
        p = bisect.bisect_right(position_p, inis[i]) - 1
        paragraph = paragraphs[p][1] if p >= 0 else ''
        V, P, T = (_mark(pags[i].get(e)) for e in 'VPT')
        row = {'Archivo VRI': file, 'Unidad': u['id'] if u else '',
                'Estado de la unidad': ('cuarentena' if u['estado'] == 'quarantine'
                                        else 'catastro, sin colacionar' if u['estado'] == 'catastro'
                                        else 'colacionada') if u else '',
                'Párrafo VRI': paragraph, 'Palabra nº': i,
                'Empieza con': ' '.join(pal[i:i + 6]),
                'Aquí empieza': ', '.join(sorted(cuts[i])),
                'Be': _page(V),
                'Be nativa': (f'{u["id"]} · §{paragraph}' if u and paragraph else
                              (u['id'] if u else
                               (f'{PTS[_book(file)]} · §{paragraph}' if paragraph else ''))),
                'Ee': _page(P), 'Ee nativa': _pts_native(file, P),
                'Se': _page(T), 'Se nativa': _se_native(file, T),
                'Ce': '', 'Ce nativa': '', 'Ms': '', 'Cingalesa, aviso': '', 'Ms, aviso': ''}
        if verso_de[i] is not None:
            row.update(verso_en[verso_de[i]])
            if verso_de[i] != i:
                row['Verso, aviso'] = '; '.join(filter(None, ['dentro del verso que empezó en la '
                                                    f'palabra {verso_de[i]}', row['Verso, aviso']]))
        if j in ce:
            c, k = ce[j], i - u['palabra']
            pg = c['completa'][k]
            if pg is not None:
                row['Ce'] = f'{c["fichero"]}:{pg}'
                row['Ce nativa'] = ce_native(c['etiqueta'], c['fichero'])
            warnings = []
            if pg is None:
                warnings.append(c['aviso'][k] or 'sin dato: la página cambia en este tramo')
            elif c['pagina'][k] is None:
                warnings.append('página inferida: las palabras sabidas a los dos lados están en '
                              'la misma página')
            elif c['aviso'][k]:
                warnings.append(c['aviso'][k])
            if c['calla'][k]:
                warnings.append('calla aquí')
            if i in entre:
                a, b = entre[i]
                warnings.append(f'corte entre la palabra {u["palabra"] + a} y la {u["palabra"] + b}')
            row['Cingalesa, aviso'] = '; '.join(warnings)
            s = mss.get(j)
            if s is None:
                row['Ms, aviso'] = 'sin dato: la unidad no tiene archivo del Ms'
            else:
                row['Ms'], casó = s[k]
                row['Ms'] = row['Ms'] or ''
                if not row['Ms']:
                    row['Ms, aviso'] = 'sin dato: la palabra va antes de la primera que trae el Ms'
                elif not casó:
                    row['Ms, aviso'] = 'segmento aproximado: la palabra no está en el Ms'
        if ms_file is not None:
            row['Ms'], casó = ms_file[i]
            row['Ms'] = row['Ms'] or ''
            if not row['Ms']:
                row['Ms, aviso'] = 'sin dato: la palabra va antes de la primera que trae el Ms'
            elif not casó:
                row['Ms, aviso'] = 'segmento aproximado: la palabra no está en el Ms'
        rows.append(row)
    comp = check(file, raw, flow, rows, only is None, fast)
    if verso_en:
        comp['versos'] = len(verso_en)
        comp['versos sin fila en la tabla de versos'] = sum(
            1 for c in verso_en.values() if c.get('Verso, aviso') == 'sin fila en la tabla de versos')
    return rows, comp


# ───────────────────────────────────────────────────────── checks
def check(file: str, raw: str, flow: list, rows: list, completo: bool,
              fast: bool = False) -> dict:
    """What must hold. Returns counters; `0` is good.

    - `regresos Be/Ee/Se`: times the page of an edition goes down with respect to that of the previous
      cut (pages advance inside a book).
    - `notas distintas Be/Ee/Se`: XML notes whose attribute is not the mark current at the
      last word before it (the attribute is computed with those same marks).
    - `celdas de Ce vacías sin motivo`: an empty Ce cell without a warning.
    """
    r = collections.Counter()
    for col, nom in (('Be', 'Be'), ('Ee', 'Ee'), ('Se', 'Se')):
        ant = None
        for f in rows if completo else []:
            x = _mark(f[col])
            if x and ant and x < ant:
                r[f'regresos {nom}'] += 1
            ant = x or ant
    if completo:
        fins = [x[2] for x in flow]
        for mm in _NOTE.finditer(raw):
            a = _attributes(mm.group(0))
            i = bisect.bisect_right(fins, mm.start()) - 1
            if i < 0:
                continue
            for ed, nom in (('V', 'Be'), ('P', 'Ee'), ('T', 'Se')):
                if nom in a:
                    r[f'notas comprobadas {nom}'] += 1
                    if _mark(a[nom]) != _mark(flow[i][3].get(ed)):
                        r[f'notas distintas {nom}'] += 1
    for f in ([] if fast else rows):
        if f['Unidad'] and not f['Ce'] and not f['Cingalesa, aviso'] \
                and f['Estado de la unidad'] != '':
            r['celdas de Ce vacías sin motivo'] += 1
    r['filas'] = len(rows)
    return dict(r)


def reapply_native_ce(path: str) -> int:
    """Puts the `ce_native` notation into an already made table (the row's file, of the column
    `Ce`). Returns how many cells it changed."""
    with open(path, encoding='utf-8-sig', newline='') as fh:
        rows = list(csv.DictReader(fh))
    n = 0
    for f in rows:
        if f['Ce'] and f['Ce nativa']:
            nueva = ce_native(f['Ce nativa'], f['Ce'].rpartition(':')[0])
            n += nueva != f['Ce nativa']
            f['Ce nativa'] = nueva
    escribe(rows, path)
    return n


def escribe(rows: list, path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'w', encoding='utf-8-sig', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNS)
        w.writeheader()
        w.writerows(rows)


def main(argv: list) -> int:
    if '-o' in argv:
        output = argv[argv.index('-o') + 1]
    else:
        output = None
    if '--todos' in argv:
        import glob
        files = sorted({os.path.basename(f)[:-8] for f in
                           glob.glob(project_path('tipitaka-collated', 's*.mul.xml'))}
                          | set(UNCOLLATED_KHUDDAKA))
    elif '--archivo' in argv:
        files = [argv[argv.index('--archivo') + 1]]
    else:
        print(__doc__)
        return 2
    only = {argv[argv.index('--unidad') + 1]} if '--unidad' in argv else None
    fast = '--rapido' in argv
    todas, wrong = [], 0
    for a in files:
        rows, comp = construye(a, only, fast)
        todas += rows
        print(a, comp, flush=True)
        wrong += sum(v_ for k, v_ in comp.items()
                   if k.startswith(('regresos', 'notas distintas', 'celdas')))
    if output:
        escribe(todas, output)
        print(f'{len(todas)} filas → {output}')
    elif only:
        for f in todas:
            print(f)
    return 1 if wrong and '--estricto' in argv else 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
