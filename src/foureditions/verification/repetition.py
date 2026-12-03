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
