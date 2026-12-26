# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Which repetition of a passage on the witness page a note belongs to
(PLAN-concordancia-con-la-base.md, «casos borde», 2026-11-24).

When the cited witness page carries both the note's form and the base's form
between the same neighbouring words, the letter and general routes are
satisfied by whichever repetition carries the note's form. Two ways to tell
which repetition is the note's site, both on the witness page itself:

  `ordinal`        the repetitions in the VRI and on the page, each in order,
                   paired by an order-keeping alignment of their own contexts
  `page_position`  the cited page located in the VRI; the k-th repetition
                   inside it is the k-th of the page

`wrong_repetition` is the rule `verify` applies (Jorge, 2026-11-24: «usa la
posición en la página para decidirlos»; «sí»): where the pairing in order
does not find the note's form at its site (no pair, or the base's form), the
position on the page decides, and a claim whose repetition reads as the VRI
is not demonstrated. Measured in `research/precision/both_forms.py`.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.verification.repetition')

import re

WIDE = 60

def spans(chain: str, pattern: str):
    return [(m.start(), m.start() + len(pattern))
            for m in re.finditer('(?=' + re.escape(pattern) + ')', chain)]


def apart(spans: list, others: list) -> list:
    """The occurrences of one form that do not lie inside an occurrence of the
    other: `avasesā indriyā` inside `avasesā indriyā indriyā` (an addition that
    repeats the next word) is the same site, not a second repetition."""
    return [(a, b) for a, b in spans if not any(c <= a and b <= d for c, d in others)]


PAIR_FLOOR = 70     # context resemblance under which two repetitions are not paired


def _contexts(chain: str, spans: list, n: int) -> list:
    return [(a, chain[max(0, a - n):a], chain[e:e + n]) for a, e in spans]


def ordinal(B: list, ia: int, note: str, base: str, sn: list, sb: list,
             chain: str, left: str, right: str) -> str:
    """**Repetitions paired in order** (Jorge, 2026-11-24: «si hay dos iguales,
    podemos enumerarlos según número de aparición»). The repetitions of the
    passage —either form between the same neighbours— in the VRI span and in
    the witness page, each in order of appearance, are paired by an order-
    keeping alignment that scores each pair by the resemblance of its own
    contexts (`WIDE` letters on each side; a pair under `PAIR_FLOOR` is not
    made). The note's site takes the form of the page's repetition paired with
    the VRI's; unpaired: `sin_par`. Plain counting failed both ways (read
    2026-11-24): the VRI span carries padding and the page another stretch
    (MN 139, Vin I.38, Yam I.7), and the VRI may repeat on the page a passage the
    witness writes otherwise in its second occurrence (AN 6.82, the list of
    AN 6.81), where the best context alone picks the wrong repetition."""
    from rapidfuzz import fuzz
    vb = ''.join(B)
    site = len(''.join(B[:ia - 1]))
    vn, vbase = spans(vb, note), spans(vb, base)
    vn, vbase = apart(vn, vbase), apart(vbase, vn)
    V = _contexts(vb, sorted(vn + vbase), WIDE)
    W = _contexts(chain, sorted(sn + sb), WIDE)
    kinds = {a: 'nota' for a, _ in sn} | {a: 'base' for a, _ in sb}
    if site not in [a for a, _, _ in V]:
        return 'sin_par'
    m, n = len(V), len(W)
    sim = [[(fuzz.ratio(V[i][1], W[j][1]) + fuzz.ratio(V[i][2], W[j][2])) / 2
            for j in range(n)] for i in range(m)]
    D = [[0.0] * (n + 1) for _ in range(m + 1)]
    for i in range(m - 1, -1, -1):
        for j in range(n - 1, -1, -1):
            best = max(D[i + 1][j], D[i][j + 1])
            if sim[i][j] >= PAIR_FLOOR:
                best = max(best, sim[i][j] - PAIR_FLOOR + 1 + D[i + 1][j + 1])
            D[i][j] = best
    def trace(order):
        i = j = 0
        while i < m and j < n:
            moves = {'diag': sim[i][j] >= PAIR_FLOOR
                     and D[i][j] == sim[i][j] - PAIR_FLOOR + 1 + D[i + 1][j + 1],
                     'v': D[i][j] == D[i + 1][j], 'w': D[i][j] == D[i][j + 1]}
            mv = next(x for x in order if moves[x])
            if mv == 'diag':
                if V[i][0] == site:
                    return kinds[W[j][0]]
                i, j = i + 1, j + 1
            elif mv == 'v':
                if V[i][0] == site:
                    return 'sin_par'
                i += 1
            else:
                j += 1
        return 'sin_par'
    # an optimal pairing that is not the only one (identical contexts: MN 102,
    # Vibh I.17 read 2026-11-24) decides nothing: every tie-break must agree
    answers = {trace(o) for o in (('diag', 'v', 'w'), ('diag', 'w', 'v'),
                                  ('v', 'w', 'diag'), ('w', 'v', 'diag'))}
    return answers.pop() if len(answers) == 1 else 'sin_par'


def _page_bounds(p: dict, W: list, lo2: int, chain: str, vb: str):
    """The cited page's start and end in the letters of the widened VRI `vb`:
    the edition's own page marks in the VRI (PTS `P`, Thai `T`) where it has
    them; otherwise (BJT, Khmer, Mahāsaṅgīti, books whose `P` marks are
    another pagination) the page's first and last 80 letters located in the
    VRI (`partial_ratio_alignment`, ≥ 80)."""
    import bisect
    from foureditions.verification import verify as ve
    _, before, marks, _ = ve._index(p['archivo'])
    ms = marks.get(ve._PB.get(p['edicion']), [])
    if p['edicion'] == 'Ee' and p['archivo'] in ve._EE_WITHOUT_MARKS:
        ms = []
    if ms:
        i = bisect.bisect_right(ms, p['_ini']) - 1
        if 0 <= i and i + 1 < len(ms):
            a, b = before[ms[i]], before[ms[i + 1]]
            if b - a <= ve.SPAN_LIMIT:
                pre = lambda w: len(''.join(ve.letters(x) for x in W[lo2:w]))
                return pre(a), pre(b)
    from rapidfuzz.fuzz import partial_ratio_alignment as pra
    h, t = pra(chain[:80], vb), pra(chain[-80:], vb)
    if h.score >= 80 and t.score >= 80 and h.dest_start < t.dest_end:
        return h.dest_start, t.dest_end
    return None


def page_position(p, W, Bw, lo2, ia, note, base, sn, sb, chain) -> str:
    """**By position on the page** (Jorge, 2026-11-24: «usa la posición en la
    página para decidirlos»). The note's site as a share of the cited page in
    the VRI (`_page_bounds`): the k-th repetition (either form) inside the page
    in the VRI is the k-th of the witness page, when both have as many;
    otherwise `sin_posicion`. (The site as a share of the page, nearest
    repetition, was tried first: it contradicted the order pairing in 1,403 of
    7,596 cases both decided, and in 4 read the order was right.)"""
    from foureditions.verification import verify as ve
    B = [ve.letters(w) for w in Bw]
    vb = ''.join(B)
    site = len(''.join(B[:ia - 1]))
    bounds = _page_bounds(p, W, lo2, chain, vb)
    if not bounds or bounds[1] <= bounds[0] or not chain:
        return 'sin_posicion'
    vn, vbs = spans(vb, note), spans(vb, base)
    vn, vbs = apart(vn, vbs), apart(vbs, vn)
    inside = sorted(x for x, _ in vn + vbs if bounds[0] <= x < bounds[1])
    wit = sorted([(x, 'nota') for x, _ in sn] + [(x, 'base') for x, _ in sb])
    if site not in inside or len(inside) != len(wit):
        return 'sin_posicion'
    return wit[inside.index(site)][1]




#: **By the word address** (Jorge, 2026-12-10: «el localizador no crea ID para las unidades?»;
#: «sí, usa la dirección en la fase 2»). A reading the collation checked at its word address
#: (`at`, `at-check`) is at that address: which repetition it is is known. What is left to ask
#: is whether that address is the note's site: whether the witness's words around it resemble
#: the VRI's around the lemma at least as well as any other place of the page (and the pages on
#: each side) where the witness reads the lemma as the base. Another such place nearer by
#: `ADDRESS_MARGIN` points, and at least `ADDRESS_FLOOR`, → `base`: the note's form stands in
#: another repetition. A tie (identical repetitions) decides nothing: `nota`, the collation's
#: own ordered alignment placed it.
ADDRESS_CONTEXT = 6     # VRI words of context on each side of the lemma
ADDRESS_MARGIN = 10     # points (0-100) another site's context must win by
ADDRESS_FLOOR = 70      # and the least it must reach
_TRAILING = re.compile(r'^(.*?)(\d+)$')


def _parse_address(at: str):
    """`ref#7`, `ref#7-9`, `ref#7..ref2#2` → ((ref, first), (ref, last)), ordinals from 1."""
    def one(x):
        ref, _, o = x.rpartition('#')
        a, _, b = o.partition('-')
        return (ref, int(a), int(b or a)) if ref and a.isdigit() and (b or a).isdigit() else None
    parts = [one(x) for x in (at or '').split('..')]
    if not parts or None in parts:
        return None
    return (parts[0][0], parts[0][1]), (parts[-1][0], parts[-1][2])


def _adjacent(ref: str, d: int):
    m = _TRAILING.match(ref)
    if not m or int(m.group(2)) + d < 1:
        return None
    return f'{m.group(1)}{int(m.group(2)) + d}'


#: `{ref: words}` read before the real sheets: the fabricated witnesses' (`ground_truth.sheets_of`)
FABRICATED_SHEETS: dict = {}


def _sheet_words(sig: str, ref: str) -> list:
    from foureditions.sources import raw_map
    if ref in FABRICATED_SHEETS or (ref or '').startswith('fab-'):
        return list(FABRICATED_SHEETS.get(ref, ()))
    got = raw_map.sheet(sig, ref) if ref else None
    return list(got[0]) if got else []


#: Measured and read on 2026-12-10 (133 cases, the review sheet of phase 3): of 72 the first
#: version marked, 31 were the note's own site, in four kinds, each answered here:
#:   1. the lemma inside the note's own form (`ārāmavatthu` in `ārāmavatthuṃ`): a place where the
#:      witness reads the base must begin and end on its word boundaries;
#:   2. an abbreviation inside the address or around it written `°`, `k. h.`: abstain (`abrevia`);
#:   3. the other place in the neighbouring sutta (AN 6.81 for 6.82, Ud 7.1 for 7.2): it must lie
#:      where the nearest note of the same edition in the unit puts the site (`NEIGHBOUR_REACH`);
#:   4. a neighbouring note's variant in the context (Vin III.5: Cᵉ «dutiyampi» for «atha kho»):
#:      the VRI context is compared as the witness should read it, the same edition's notes
#:      around applied (`_expected`).
USE_EXPECTED = False    # correction 4: measured 2026-12-10, off (loses 9 of 27 right)
USE_NEIGHBOUR = False   # correction 3: measured 2026-12-10, off (loses 15 of 27 right)
USE_UNIT = True         # correction 3': the unit's stretch, its first to its last address
USE_SIDES = True        # correction 5: the other place no worse on either side
LAST: dict = {}         # the context score at the address of the last call (measurement)
SINGLE_ONLY = False     # judge only when the witness reads the base once more in the unit's stretch
NEIGHBOUR_REACH = 30    # words: least distance from the site the nearest neighbour note predicts
_NEIGHBOURS: dict = {}
TEXTUAL = ('lectura', 'omisión', 'adición (inserts X)')


def _same_edition(p: dict) -> list:
    """`(unit, note, start, end, class, reading, address)` of every textual claim of `p`'s edition
    in its file, from the verifier's own claims (`verify._FILE_CLAIMS`); [] without them."""
    from foureditions.verification import verify as ve
    got = ve._FILE_CLAIMS.get(p.get('archivo'))
    if not got:
        return []
    key = (p['archivo'], got[0], p['edicion'])
    if key not in _NEIGHBOURS:
        if len(_NEIGHBOURS) > 64:
            _NEIGHBOURS.clear()
        out = []
        for q in got[1]:
            if q.get('edicion') != p['edicion'] or q.get('aparato') or q.get('clase') not in TEXTUAL:
                continue
            c = ve.Claim(q)
            n = ve._lemma(c['texto'], c['clase'], c['_antes'])
            out.append((c['unidad'], c['nota'], c['_wi'] - n, c['_wi'], c['clase'],
                        ve._reading(c['clausula']), (c.get('direccion') or {}).get('at')))
        _NEIGHBOURS[key] = out
    return _NEIGHBOURS[key]


def _expected(W: list, wi: int, k: int, notes: list, me: tuple) -> tuple:
    """The VRI words on each side of the lemma as the witness should read them: the same
    edition's notes there applied (a reading put in, an omission taken out, an addition added).
    A partial reading (`pati-`) or an abbreviated one is left as the VRI has it."""
    lo, hi = max(0, wi - k - 4 * ADDRESS_CONTEXT), min(len(W), wi + 4 * ADDRESS_CONTEXT)
    rep, ins = {}, {}
    for u, n, s, e, cl, r, _ in notes:
        if (u, n) == me or e < lo or s > hi or (s < wi and e > wi - k):
            continue
        ws = (r or '').split()
        if cl == 'adición (inserts X)':
            if ws:
                ins.setdefault(e, []).extend(ws)
        elif cl == 'omisión' and s < e:
            rep[s] = (e, [])
        elif cl == 'lectura' and s < e and ws and '…' not in r and not r.startswith('-') \
                and not r.endswith('-'):
            rep[s] = (e, ws)
    left, i = [], lo
    while i < wi - k:
        left += ins.get(i, [])
        if i in rep and rep[i][0] <= wi - k:
            e, ws = rep[i]
            left += ws
            i = e
            continue
        left.append(W[i])
        i += 1
    left += ins.get(wi - k, []) if k else []
    right, i = list(ins.get(wi, [])) if k else [], wi
    while i < hi and len(right) < ADDRESS_CONTEXT:
        if i in rep:
            e, ws = rep[i]
            right += ws
            i = e
            continue
        right.append(W[i])
        i += 1
        right += ins.get(i, [])
    return left[-ADDRESS_CONTEXT:], right[:ADDRESS_CONTEXT]


def _abbreviated(w: str, L) -> bool:
    x = L(w)
    return '…' in w or '°' in w or x in ('pe', 'la') or (len(x) == 1 and w.rstrip(',;:').endswith('.'))


def address_site(p: dict, k: int, sig: str = None) -> str:
    """`nota`, `base`, or why it cannot say (`sin_direccion`, `sin_hoja`, `sin_contexto`,
    `abrevia`): is the reading's word address the note's site (see `ADDRESS_CONTEXT`)?"""
    from rapidfuzz import fuzz
    from foureditions.verification import verify as ve
    sig = sig or p.get('edicion')
    d = p.get('direccion') or {}
    if p.get('clase') != 'lectura' or not d.get('at') or d.get('at-check') not in ('literal', 'division'):
        return 'sin_direccion'
    got = _parse_address(d['at'])
    if not got:
        return 'sin_direccion'
    (ref, first), (ref2, last) = got
    refs = [_adjacent(ref, -1), ref] + ([ref2] if ref2 != ref else []) + [_adjacent(ref2, 1)]
    words, at_of = [], {}
    for r in refs:
        ws = _sheet_words(sig, r)
        if r:
            at_of[r] = len(words)
        words += ws
    if ref not in at_of or ref2 not in at_of or not words:
        return 'sin_hoja'
    a, b = at_of[ref] + first - 1, at_of[ref2] + last
    if not (0 <= a < b <= len(words)):
        return 'sin_hoja'
    L = ve.letters
    W, wi = p['_W'], p['_wi']
    notes = _same_edition(p)
    me = (p.get('unidad'), p.get('nota'))
    el, er = _expected(W, wi, k, notes if USE_EXPECTED else [], me)
    vl, vr = ''.join(L(w) for w in el), ''.join(L(w) for w in er)
    lem = ''.join(L(w) for w in W[wi - k:wi])
    if not vl or not vr or not lem:
        return 'sin_contexto'
    # an abbreviation in the address or around it (the witness writes the passage short there):
    # its context cannot be compared; abstain
    if any(_abbreviated(w, L) for w in words[max(0, a - ADDRESS_CONTEXT):b + ADDRESS_CONTEXT]):
        return 'abrevia'
    starts, parts, n = [], [], 0
    for w in words:
        x = L(w)
        starts.append(n)
        parts.append(x)
        n += len(x)
    starts.append(n)
    chain = ''.join(parts)
    word_of = {s_: j_ for j_, s_ in enumerate(starts)}
    sa, sb = starts[a], starts[b]
    if len(chain[max(0, sa - len(vl)):sa]) < len(vl) // 2 or len(chain[sb:sb + len(vr)]) < len(vr) // 2:
        return 'sin_contexto'
    # where the nearest note of the same edition in the unit, by the VRI, puts this site; and
    # the unit's stretch: from its earliest note's address to its latest's (VRI order)
    near, first_n, last_n = None, None, None
    for u, n_, s, e, cl, r, at in notes:
        if u != me[0] or not at:
            continue
        g = _parse_address(at)
        if not g:
            continue
        if first_n is None or s < first_n[0]:
            first_n = (s, g[0])
        if last_n is None or s > last_n[0]:
            last_n = (s, g[1])
        if n_ == me[1] or g[0][0] not in at_of:
            continue
        gap = (wi - k) - s
        if near is None or abs(gap) < abs(near[1]):
            near = (at_of[g[0][0]] + g[0][1] - 1 + gap, gap)
    lo_w = at_of[first_n[1][0]] + first_n[1][1] - 1 if USE_UNIT and first_n and first_n[1][0] in at_of else None
    hi_w = at_of[last_n[1][0]] + last_n[1][1] if USE_UNIT and last_n and last_n[1][0] in at_of else None
    if not USE_NEIGHBOUR:
        near = None

    def sides(s, e):
        return fuzz.ratio(vl, chain[max(0, s - len(vl)):s]), fuzz.ratio(vr, chain[e:e + len(vr)])

    hl, hr = sides(sa, sb)
    here = (hl + hr) / 2
    LAST['here'] = here
    best, others = 0.0, 0
    for s, e in spans(chain, lem):
        if not (e <= sa or s >= sb) or s not in word_of or e not in word_of:
            continue
        if near is not None and abs(word_of[s] - near[0]) > max(NEIGHBOUR_REACH, abs(near[1]) // 2):
            continue
        if (lo_w is not None and word_of[s] < lo_w) or (hi_w is not None and word_of[e] > hi_w):
            continue
        others += 1
        ol, orr = sides(s, e)
        if USE_SIDES and (ol < hl or orr < hr):
            continue
        best = max(best, (ol + orr) / 2)
    if SINGLE_ONLY and others != 1:
        return 'nota' if others == 0 else 'varias'
    return 'base' if best >= ADDRESS_FLOOR and best >= here + ADDRESS_MARGIN else 'nota'


#: **A widening window** (Jorge, 2026-12-10: «puedes abrir la ventana de cada instancia, comparar
#: con fuzz y determinar cuál lectura es la correcta. la ventana se abre progresivamente hasta que
#: el diff marque tendencia»). Every candidate —the address, and each place in the unit's stretch
#: where the witness reads the lemma as the base, on word boundaries— is compared with the VRI
#: around the lemma, `WIDEN` words on each side, wider each time; the first width at which one
#: candidate leads all others by `TREND` points, and led at the width before too, decides.
WIDEN = (4, 6, 9, 13, 19, 28, 40, 60)
TREND = 8
ADAPTIVE_ABBREVIATION = True   # abstain when the witness abbreviates at or around the address
WIDEN_SIDES = False            # a base leader must be no worse than the address on either side


def address_site_widening(p: dict, k: int, sig: str = None) -> str:
    """`nota`, `base`, `empate` (no trend at the widest window), or why it cannot say."""
    from rapidfuzz import fuzz
    from foureditions.verification import verify as ve
    sig = sig or p.get('edicion')
    d = p.get('direccion') or {}
    if p.get('clase') != 'lectura' or not d.get('at') or d.get('at-check') not in ('literal', 'division'):
        return 'sin_direccion'
    got = _parse_address(d['at'])
    if not got:
        return 'sin_direccion'
    (ref, first), (ref2, last) = got
    refs = [_adjacent(ref, -1), ref] + ([ref2] if ref2 != ref else []) + [_adjacent(ref2, 1)]
    words, at_of = [], {}
    for r in refs:
        ws = _sheet_words(sig, r)
        if r:
            at_of[r] = len(words)
        words += ws
    if ref not in at_of or ref2 not in at_of or not words:
        return 'sin_hoja'
    a, b = at_of[ref] + first - 1, at_of[ref2] + last
    if not (0 <= a < b <= len(words)):
        return 'sin_hoja'
    L = ve.letters
    W, wi = p['_W'], p['_wi']
    lem = ''.join(L(w) for w in W[wi - k:wi])
    if not lem:
        return 'sin_contexto'
    if ADAPTIVE_ABBREVIATION and any(_abbreviated(w, L) for w in words[max(0, a - ADDRESS_CONTEXT):b + ADDRESS_CONTEXT]):
        return 'abrevia'
    starts, parts, n = [], [], 0
    for w in words:
        x = L(w)
        starts.append(n)
        parts.append(x)
        n += len(x)
    starts.append(n)
    chain = ''.join(parts)
    word_of = {s_: j_ for j_, s_ in enumerate(starts)}
    notes = _same_edition(p)
    me = (p.get('unidad'), p.get('nota'))
    first_n = last_n = None
    for u, n_, s, e, cl, r, at in notes:
        if u != me[0] or not at:
            continue
        g = _parse_address(at)
        if not g:
            continue
        if first_n is None or s < first_n[0]:
            first_n = (s, g[0])
        if last_n is None or s > last_n[0]:
            last_n = (s, g[1])
    lo_w = at_of[first_n[1][0]] + first_n[1][1] - 1 if first_n and first_n[1][0] in at_of else None
    hi_w = at_of[last_n[1][0]] + last_n[1][1] if last_n and last_n[1][0] in at_of else None
    cands = [('nota', a, b)]
    for s, e in spans(chain, lem):
        if s in word_of and e in word_of and (e <= starts[a] or s >= starts[b]):
            j, f = word_of[s], word_of[e]
            if (lo_w is not None and j < lo_w) or (hi_w is not None and f > hi_w):
                continue
            cands.append(('base', j, f))
    if len(cands) == 1:
        return 'nota'
    leader = None
    for size in WIDEN:
        vl = ''.join(L(w) for w in W[max(0, wi - k - size):wi - k])
        vr = ''.join(L(w) for w in W[wi:wi + size])
        scores, sides_ = [], []
        for kind, j, f in cands:
            sl, sr = starts[j], starts[f]
            left, right = chain[max(0, sl - len(vl)):sl], chain[sr:sr + len(vr)]
            if len(left) < len(vl) // 2 or len(right) < len(vr) // 2:
                scores.append(-1.0)          # cut short by the sheets' edge: out of the race
                sides_.append((-1.0, -1.0))
                continue
            sl_, sr_ = fuzz.ratio(vl, left), fuzz.ratio(vr, right)
            sides_.append((sl_, sr_))
            scores.append((sl_ + sr_) / 2)
        order = sorted(range(len(cands)), key=lambda i: -scores[i])
        top = order[0]
        lead = scores[top] - (scores[order[1]] if len(order) > 1 else 0)
        if scores[top] < 0:
            break
        if WIDEN_SIDES and top != 0 and (sides_[top][0] < sides_[0][0] or sides_[top][1] < sides_[0][1]):
            lead = 0.0
        if lead >= TREND:
            if leader == top:
                return cands[top][0]
            leader = top
        else:
            leader = None
    return 'empate'


#: **The address as a signal of the score** (Jorge, 2026-12-10: «sospecho que el método no
#: debería confirmar la lectura, pero sí debería dar puntaje»): what `address_site` says of a
#: reading, in the bands the reliability table counts. The context bands are those measured on
#: the fabricated bench of 2026-12-10 (99.4 % valid at 90 or more, 91.1 % from 70 to 89).
SIGNAL_BANDS = ((90, 'sitio, contexto ≥90'), (70, 'sitio, contexto 70-89'), (0, 'sitio, contexto <70'))
NO_SIGNAL = 'sin juicio'


def address_signal(W: list, wi: int, k: int, sig: str, d: dict, unit=None, note=None,
                   file=None) -> str:
    """The band of «`sig` reads its reading at the VRI words `W[wi-k:wi]`, at the address `d`»
    (`{'start': (ref, n), 'end': (ref, n), 'check': …}`, as `collate` gives it)."""
    if not d or d.get('check') not in ('literal', 'division'):
        return NO_SIGNAL
    from foureditions.apparatus.collated import address_text
    p = {'clase': 'lectura', 'edicion': sig, '_W': W, '_wi': wi, 'unidad': unit, 'nota': note,
         'archivo': file,
         'direccion': {'at': address_text(tuple(d['start']), tuple(d['end'])), 'at-check': d['check']}}
    LAST.clear()
    try:
        said = address_site(p, k)
    except Exception:
        return NO_SIGNAL
    if said == 'nota':
        here = LAST.get('here', 0)
        return next(name for floor, name in SIGNAL_BANDS if here >= floor)
    return {'base': 'otro sitio', 'abrevia': 'abrevia'}.get(said, NO_SIGNAL)


def wrong_repetition(p: dict, chain: str, W: list, lo: int, hi: int, k: int,
                     reading: str) -> bool:
    """True when the note's form and the base's are both on the page and the
    note's site is a repetition the witness reads as the VRI (see the module)."""
    from foureditions.verification import verify as ve
    lo2, hi2 = max(0, lo - (hi - lo)), min(len(W), hi + (hi - lo))
    Bw = W[lo2:hi2]
    B = [ve.letters(w) for w in Bw]
    ia, ip = p['_wi'] - lo2 - k, p['_wi'] - lo2
    if ia < 1 or ip >= len(B):
        return False
    note = B[ia - 1] + (reading if p['clase'] != 'omisión' else '') + B[ip]
    base = B[ia - 1] + ''.join(B[ia:ip]) + B[ip]
    if note == base or note not in chain or base not in chain:
        return False
    sn, sb = spans(chain, note), spans(chain, base)
    sn, sb = apart(sn, sb), apart(sb, sn)
    if not sn or not sb:
        return False
    if ordinal(B, ia, note, base, sn, sb, chain, '', '') == 'nota':
        return False
    return page_position(p, W, Bw, lo2, ia, note, base, sn, sb, chain) == 'base'
