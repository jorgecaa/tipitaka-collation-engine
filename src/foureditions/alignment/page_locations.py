"""medir_paginas_bjt — how many Sinhalese references of the XML cite a page that is not theirs?

Only measures (Jorge, 2026-10-25: "number 1, only to measure"). It does not change the XML, nor the collation, nor
any source. A question of `PLAN-referencias.md`.

WHY IT IS NEEDED
    The Sinhalese page of each note (`Ce=`) is given by `collate.paginas_del_testigo`, which matches by
    content the collation text with the pages of the window. If the neighbouring sutta repeats the
    formula, it may match its copy: SN 55.41, notes 10 and 11, cite 234 and their text is on
    232. In a fabricated case it fails this way in two of five scenarios (division unified by the
    collation and formula at the end; formula of the previous sutta at the start). Searching the context on the
    page does not serve to count it (it fails precisely in formulas) and aligning by order with the
    whole window does not either (in the series of nearly identical suttas of the Aṅguttara it goes to another copy).

WHAT IT DOES
    1. **The unit's stretch in the Sinhalese, by the edition's own index**
       (`bjt.tree()`, `bjt-tree.json`): from the entry where the unit starts to the entry
       where what follows it starts. It is taken from the already checked link of `enlace_bjt.site` where
       it exists (DN, MN, AN, Ja, Thag, Vv, Ud, Iti) and, if not, from the BJT label the
       table carries (`bjt.id`, `sn 5. 11. 5. 1.` → node `sn-5-11-5-1`; a node with children goes from its first
       leaf to the leaf following the last).
    2. **The stretch is checked against the VRI before using it**: the unit's vocabulary in the
       VRI has to reappear in the stretch (`pali_norm.vocabulary_overlap` ≥ 0.5, the bar of
       `build_foureditions`) and **more than in the previous stretch and in the next**. If a neighbour
       ties or wins (a series of nearly identical suttas), the stretch is doubtful and the unit is not measured:
       it is counted apart. It also holds for the link by structure of `enlace_bjt`, which in a
       series may be shifted (AN 4.128–4.130, one unit ahead).
    3. **Inside the stretch, the page of each VRI word, by order**: the unit's words are aligned word
       by word (difflib, like `verifica`'s order route) with those
       of the stretch, each with its page; a word that does not match takes that of the last one that matched.
       In stretches of up to `LETTERS_M4` letters the same is also computed **by letters without
       spaces** (word division stops mattering), as a second route.
    Only what the two routes say counts as «on another page», or the one route when the stretch
    is too long for the letters one. If they disagree with each other, nothing is asserted (MN 37 note 39:
    by words it comes out 600, by letters 598, the cited one and the right one).
    4. **Each Cᵉ claim of the XML is compared with the page it cites** (`Ce-facs`), at the same
       point the collation uses (`collate._collate`, `aqui`): reading and addition, the first word
       of the lemma; omission and `inserts …pe…`, the VRI word just before.

WHAT IT DOES NOT MEASURE
    - Units without a checked stretch (without a node in the index, a link that does not pass the bar, or
      a neighbour that ties). They are given by cause.
    - Whether the note's READING belongs to the unit: only where the site falls (AN 4.108, note 8, carries a
      reading of AN 4.110; here it would come out as «different page», not as a foreign reading).
    - The Sutta Nipāta, the Khuddakapāṭha, the Dhammapada and the Therīgāthā, which have no link with the
      index in `enlace_bjt` and whose label in the table is not always theirs.

USAGE
    python3 medir_paginas_bjt.py             # measures the whole XML and writes informes/paginas-bjt.json
    python3 medir_paginas_bjt.py --banco     # only the fabricated and the known cases
"""
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
import bisect
import collections
import difflib
import json
import os
import re
import sys

from foureditions.sources import bjt as bjt
from foureditions.alignment import bjt_link as enlace_bjt
from foureditions.alignment import pali_norm as pn
from foureditions.verification import verify as v

ROOT = workspace_root()
OUTPUT = project_path('informes', 'paginas-bjt.json')
THRESHOLD = 0.5            # the link's bar, the same as build_foureditions
LETTERS_M4 = 20000       # up to here it is also computed by letters
_UNIT = re.compile(r'<note type="collation-unit"[^>]*unit="([^"]+)"')
_FACSIMILE = re.compile(r'Ce-facs="bjt:([^":]+):(\d+)"')


# ---------------------------------------------------------------- the stretch
def _sheets_of(file_prefix: str) -> list:
    return enlace_bjt._sheets(file_prefix)


def _key(label: str) -> str:
    """`sn 5. 11. 5. 1.` → `sn-5-11-5-1`."""
    parts = re.findall(r'[a-z]+|\d+', (label or '').lower())
    return '-'.join(parts)


def _by_label(label: str):
    """(node, next) for a BJT label, or (None, None)."""
    key = _key(label)
    a = bjt.tree()
    if not key or key not in a:
        return None, None
    sheets = _sheets_of(key.split('-')[0])
    inside = [i for i, (k, _) in enumerate(sheets) if k == key or k.startswith(key + '-')]
    if not inside:
        return None, None
    i, j = inside[0], inside[-1]
    return sheets[i][1], (sheets[j + 1][1] if j + 1 < len(sheets) else None)


def nodes(unit: dict):
    """(node, next, where it comes from) of a unit of `foureditions.json`."""
    unit_id = unit['id']
    n, s = enlace_bjt.site(unit_id)
    if n:
        return n, s, 'enlace_bjt'
    n, s = _by_label((unit.get('bjt') or {}).get('id', ''))
    if n:
        return n, s, 'etiqueta de la tabla'
    return None, None, None


BOUND_UNTIL_END_OF_FILE = True


def entradas(node, siguiente) -> list:
    """`[(page, words in letters)]` of the stretch: the body entries from `nodo` up to
    `siguiente`, excluded, with the same bound as `enlace_bjt.texto`."""
    fich, pag, ei = node[2], node[3], node[4]
    end = siguiente[3] if siguiente and siguiente[2] == fich else None
    # the next node is in another file: the stretch reaches the end of this one, not the bound
    bound = not (siguiente and siguiente[2] != fich and BOUND_UNTIL_END_OF_FILE)
    out, n = [], 0
    for p in bjt.pages(fich, pag, end):
        e = p.entries
        desde = ei if p.page_no == pag else 0
        hasta = (siguiente[4] if (siguiente and siguiente[2] == fich and p.page_no == end)
                 else len(e))
        for x in e[desde:hasta]:
            if not x.is_body:
                continue
            w = [l for l in (v.letters(t) for t in
                             v.words(pn.normalize(bjt.clean(x.text or ''), 'bjt'))) if l]
            out.append((p.page_no, w))
            n += 1
        if end is None and bound and n > 400:
            break
    return out


def _neighbors(node, siguiente):
    """The stretches before and after the unit's, in the same index, for the control:
    the leaf before `nodo` (up to `nodo`) and what starts at `siguiente` (up to the leaf that
    follows it). A unit of several leaves (a group of the Aṅguttara) is not compared with itself."""
    sheets = _sheets_of(node[2].split('-')[0])
    order = [n for _, n in sheets]
    out = []
    if node in order:
        i = order.index(node)
        if i > 0:
            out.append((order[i - 1], node))
    if siguiente is not None and siguiente in order:
        j = order.index(siguiente)
        out.append((siguiente, order[j + 1] if j + 1 < len(order) else None))
    return out


def check(vri: list, node, siguiente) -> tuple:
    """(state, own overlap, best neighbouring overlap). State: `bueno`, `no pasa la barra`,
    `un vecino empata o gana`."""
    vri_text = ' '.join(vri)
    propio = pn.vocabulary_overlap(vri_text, ' '.join(w for _, ws in entradas(node, siguiente)
                                                  for w in ws))
    neighbors = max((pn.vocabulary_overlap(vri_text, ' '.join(w for _, ws in entradas(a, b) for w in ws))
               for a, b in _neighbors(node, siguiente)), default=0.0)
    if propio < THRESHOLD:
        return 'no pasa la barra', propio, neighbors
    if neighbors >= propio:
        return 'un vecino empata o gana', propio, neighbors
    return 'bueno', propio, neighbors


# ---------------------------------------------------------------- the page of each word
def _fill(out: list) -> list:
    ult = None
    for k, x in enumerate(out):
        if x is None:
            out[k] = ult
        else:
            ult = x
    return out


def by_words(vri: list, span: list, leidas: bool = False):
    """The witness page of each word of `vri`, by order word by word.
    With `leidas`, it also returns which words it really matched (the others carry the page of
    the last that matched: it is what the reference table calls «calla»)."""
    T, pg = [], []
    for p, ws in span:
        T += ws
        pg += [p] * len(ws)
    out = [None] * len(vri)
    for a, b, n in difflib.SequenceMatcher(None, vri, T, autojunk=False).get_matching_blocks():
        for k in range(n):
            out[a + k] = pg[b + k]
    if leidas:
        matched = [x is not None for x in out]
        return _fill(out), matched
    return _fill(out)


def by_letters(vri: list, span: list, leidas: bool = False):
    """The same, by letters without spaces: word division does not count."""
    S, dueño = [], []
    for i, w in enumerate(vri):
        S.append(w)
        dueño += [i] * len(w)
    TT, pp = [], []
    for p, ws in span:
        for w in ws:
            TT.append(w)
            pp += [p] * len(w)
    S, TT = ''.join(S), ''.join(TT)
    out = [None] * len(vri)
    for a, b, n in difflib.SequenceMatcher(None, S, TT, autojunk=False).get_matching_blocks():
        for k in range(n):
            i = dueño[a + k]
            if out[i] is None:
                out[i] = pp[b + k]
    if leidas:
        matched = [x is not None for x in out]
        return _fill(out), matched
    return _fill(out)


# ---------------------------------------------------------------- the XML's claims
def _word_in(file: str, position: int) -> int:
    W, before, _, raw = v._index(file)
    ks = sorted(before)
    i = bisect.bisect_right(ks, position) - 1
    k = ks[i] if i >= 0 else 0
    return (before[k] if i >= 0 else 0) + len(v._words(raw[k:position]))


def _vri_spans() -> dict:
    """{(file, unit): (first word, word after the last)} in `verifica._index`."""
    out = {}
    from foureditions.apparatus import xml_notes
    for f in sorted(os.listdir(xml_notes.XML)):
        if not f.endswith('.mul.xml'):
            continue
        file = f[:-len('.mul.xml')]
        raw = v._index(file)[3]
        ms = [(m.start(), m.group(1)) for m in _UNIT.finditer(raw)]
        for j, (position, u) in enumerate(ms):
            end = ms[j + 1][0] if j + 1 < len(ms) else len(raw)
            out[(file, u)] = (_word_in(file, position), _word_in(file, end))
    return out


def site(p: dict) -> int:
    """The VRI word whose page the collation gives for this claim (`collate._collate`)."""
    k = v._lemma(p['texto'], p['clase'], p['_antes'])
    start = p['_wi'] - k
    return start - 1 if p['clase'] in ('omisión', 'inserts …pe…') else start


def measure(only: set = None) -> dict:
    units = {u['id']: u for u in json.load(open(project_path('foureditions.json'),
                                                  encoding='utf-8'))}
    population = [p for p in v.claims() if p['edicion'] == 'Ce'
           and (only is None or p['unidad'] in only)]
    por_unidad = collections.defaultdict(list)
    for p in population:
        por_unidad[(p['archivo'], p['unidad'])].append(p)
    spans = _vri_spans()
    result = collections.Counter()
    sin_tramo = collections.Counter()
    rows = []
    for (file, u), ps in sorted(por_unidad.items()):
        W, _, _, raw = v._index(file)
        a, b = spans[(file, u)]
        vri = [v.letters(w) for w in W[a:b]]
        ud = units.get(u)
        node, sig, origin = nodes(ud) if ud else (None, None, None)
        if not node:
            sin_tramo['sin nodo en el índice de la cingalesa'] += len(ps)
            continue
        state, propio, neighbors = check(vri, node, sig)
        # In a series of nearly identical suttas the vocabulary does not separate the unit from its neighbour and
        # the control ties (AN 4.129: 0.88 and 0.88). It is not measured, also when the stretch comes from the
        # link by structure: there, in AN 4.128–4.130, the enumeration of `enlace_bjt` goes one
        # ahead (its «AN 4.129» is the Cakkavattiacchariya, which in the VRI is 4.130).
        if state != 'bueno':
            sin_tramo[f'tramo no comprobado: {state}'] += len(ps)
            rows += [dict(unidad=u, nota=p['nota'], resultado=f'sin medir: {state}',
                           solape=round(propio, 2), vecino=round(neighbors, 2)) for p in ps]
            continue
        span = entradas(node, sig)
        m5 = by_words(vri, span)
        m4 = by_letters(vri, span) if sum(map(len, vri)) <= LETTERS_M4 else None
        for p in ps:
            m = _FACSIMILE.search(raw[p['_ini']:p['_fin']])
            if not m:
                result['la nota no trae Ce-facs'] += 1
                continue
            fich, citation = m.group(1), int(m.group(2))
            if fich != node[2]:
                result['cita otro archivo que el del tramo'] += 1
                continue
            i = site(p) - a
            if not 0 <= i < len(vri) or m5[i] is None:
                result['el sitio no cae en el tramo'] += 1
                continue
            d5 = m5[i] - citation
            d4 = None if m4 is None or m4[i] is None else m4[i] - citation
            if d5 == 0 and (d4 is None or d4 == 0):
                r = 'en la página citada'
            elif d5 == 0 or d4 == 0:
                r = 'los dos caminos discrepan entre sí'
            elif d4 is None:
                r = 'en otra página (un camino)'
            elif d4 == d5:
                r = 'en otra página (los dos caminos)'
            else:
                r = 'en otra página, cada camino en una distinta'
            result[r] += 1
            if not r.startswith('en la página citada'):
                rows.append(dict(unidad=u, nota=p['nota'], clase=p['clase'],
                                  clausula=p['clausula'], cita=f'{fich}:{citation}',
                                  orden_palabras=m5[i], orden_letras=None if m4 is None else m4[i],
                                  resultado=r, origen=origin, solape=round(propio, 2),
                                  vecino=round(neighbors, 2)))
    return {'medidas': dict(result), 'sin medir': dict(sin_tramo), 'casos': rows}


# ---------------------------------------------------------------- checks
def bench() -> bool:
    """Cases with known truth. They all have to come out right before believing `measure()`.

    Fabricated: the alignment inside the stretch (a unit crossing a page, a formula
    repeated inside the unit, different word division). Real: the four
    shifted ones checked by reading the pages (SN 55.41 n. 10 and 11 → 232, DN 26 n. 118 → 130,
    AN 4.129 n. 4 → 254) and six whose citation was checked as good (SN 35.15 n. 5, AN 8.62 n. 2,
    AN 10.134 n. 1, SN 55.9 n. 1, MN 37 n. 39, Snp 5.6 n. 1 —this last without a stretch, it counts if it
    does not come out as shifted—)."""
    ok = True
    W = lambda t: [v.letters(x) for x in t.split()]
    F = 'atha kho asaṅkhyeyyo appameyyo mahāpuññakkhandho tveva saṅkhyaṃ gacchati'
    F_bjt = 'atha kho asaṅkheyyo appameyyo mahāpuññakkhandhotveva saṅkhaṃ gacchati'
    intro = 'cattārome bhikkhave puññābhisandā kusalābhisandā sukhassāhārā katame cattāro'
    similarity = 'seyyathāpi bhikkhave mahāsamudde na sukaraṃ udakassa pamāṇaṃ gaṇetuṃ'
    cases = [
        ('cruza de página con la fórmula a los dos lados',
         W(' '.join([intro, F, similarity, F, 'idamavoca bhagavā'])),
         [(40, W(' '.join([intro, F_bjt, similarity]))), (42, W(' '.join([F_bjt, 'idamavoca bhagavā'])))],
         [40] * len(W(' '.join([intro, F, similarity]))) + [42] * len(W(F + ' idamavoca bhagavā')))]
    for name, vri, span, ground_truth in cases:
        for method in (by_words, by_letters):
            r = method(vri, span)
            is_ok = sum(x == y for x, y in zip(r, ground_truth))
            print(f'  fabricado · {name} · {method.__name__}: {is_ok}/{len(ground_truth)}')
            ok &= is_ok == len(ground_truth)
    desplazadas = {('SN 55.41', '10'): 232, ('SN 55.41', '11'): 232, ('DN 26', '118'): 130,
                   ('AN 4.129', '4'): 254}
    good = {('SN 35.15', '5'), ('AN 8.62', '2'), ('AN 10.134', '1'), ('SN 55.9', '1'),
              ('MN 37', '39'), ('Snp 5.6', '1')}
    units = {u for u, _ in desplazadas} | {u for u, _ in good}
    r = measure(only=units)
    cases = {(c['unidad'], str(c['nota'])): c for c in r['casos']}
    for k, pag in desplazadas.items():
        c = cases.get(k)
        is_ok = bool(c and c.get('orden_palabras') == pag
                    and c['resultado'].startswith('en otra página'))
        # in a series it cannot be measured; it holds if it says so, never if it takes it as good
        sin = bool(c and c['resultado'].startswith('sin medir'))
        print(f'  real · {k[0]} n. {k[1]} desplazada → {pag}:',
              'bien' if is_ok else (f'sin medir ({c["resultado"]})' if sin else f'MAL {c}'))
        ok &= is_ok or sin
    for k in good:
        c = cases.get(k)
        is_ok = c is None or not c['resultado'].startswith('en otra página')
        print(f'  real · {k[0]} n. {k[1]} cita buena:', 'bien' if is_ok else f'MAL {c}')
        ok &= is_ok
    print('  banco:', 'TODO BIEN' if ok else 'HAY FALLOS')
    return ok


def main(argv: list) -> int:
    if '--banco' in argv:
        return 0 if bench() else 1
    r = measure()
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, 'w', encoding='utf-8') as fh:
        json.dump(r, fh, ensure_ascii=False, indent=1)
    total = sum(r['medidas'].values())
    print(f'afirmaciones de Cᵉ medidas: {total}')
    for k, n in sorted(r['medidas'].items(), key=lambda x: -x[1]):
        print(f'  {n:6d}  {k}')
    print('sin medir:')
    for k, n in sorted(r['sin medir'].items(), key=lambda x: -x[1]):
        print(f'  {n:6d}  {k}')
    print(f'casos en {OUTPUT}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
