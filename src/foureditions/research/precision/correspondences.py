"""Correspondences first, groups afterwards: a prototype that nothing else uses (Jorge's A,
2026-11-26: «validar cada correspondencia y luego agrupar»).

In the joint collation the cells' boundaries are set by every witness's text together, and
one witness's reading decides where another's words fall (Ja 256: with Cᵉ reading `va` for
`ca`, `khātena` and `ca` are two cells and Sᵉ `khaṇanena` has its word; with Cᵉ corrected,
`khātena ca` is one cell and the reading is one word for two, 0.74). Here the table is still
CollateX's, but each witness's words are then read against the base's word by word, from its
own column alone: the correspondence of Sᵉ cannot depend on what Cᵉ reads.

- **Anchors**: the witness's words that are exactly the base's, in order —words, not rows: the
  rows are the joint table's and change with what another witness reads—. Only what lies
  between two anchors is read again, and only when it is short (`RUN`), the witness says
  something, and it has at most `AROUND` words more than the base: long stretches,
  abbreviations and passages written in full stay as CollateX left them.
- **Order and context**: a Needleman–Wunsch alignment of the witness's words on the base's
  between the anchors, a word being taken for another from `MATCH` likeness (by Jorge's list,
  by skeleton, then by letters). A compound the witness reads for two base words, or a base
  word it prints in two, is one correspondence when `_merge` says so —the collation's own
  rule— or when a short particle closes it (`compound`), in order.
- **What is left as CollateX put it, and recorded**: a stretch where a word of the base or of
  the witness recurs (the witness's word may go with either: a title said twice); one where a
  word of the witness stands on no base word (`imaṃ` → `ime`: read again, it would come out
  as an omission the witness does not make). A change of order is only recorded.

The rows of a stretch are then cut to one base word each, every witness's cell following its
own correspondence (an anchor row gives word for word), and the collation's steps go on from
there: an omission is a silent cell, an addition stays with the word it follows, and a
compound meets its omission in `_coherence`, as before. How the correspondences are grouped
for the note —Jorge's B— is not decided here.
"""
import contextlib

from rapidfuzz import fuzz

from foureditions.alignment import collate as co

#: the collation's rule (kept apart: while the prototype stands in for it, `co._merge` is this)
_merge = co._merge

MATCH = 0.6        # below this a witness word is never taken for a base word
GAP = 0.5          # an omitted or an added word
FUSED = 0.2        # a compound for two words, or a word printed in two
RUN = 12           # base words a stretch may have to be read again
AROUND = 3         # words a witness may have of more or of less in it
LEFT = 'correspondencias: tramo sin tocar'
UNPLACED = 'correspondencias: palabra del testigo sin sitio en el tramo (sin realinear)'
REPEATED = 'correspondencias: palabra que se repite en el tramo (ambiguo, sin realinear)'
REORDERED = 'correspondencias: palabras de más y de menos parecidas (¿cambio de orden?)'
CUT = 'correspondencias: filas cortadas palabra por palabra'


#: letters counted alike when a witness's word is taken for a base's: vowel length, the
#: retroflex and the niggahīta (`leṇḍaṃ` for `leḍḍu`, `veluriya` for `veḷuriya`)
_FOLD = {ord(a): b for a, b in zip('āīūĀĪŪṭḍṇḷṁ', 'aiuAIUtdnlṃ')}


def key(word):
    return str(word).lower().translate(_FOLD)


def alike(witness, base, siglum):
    """0..1: how much the witness's word is the base's."""
    if witness == base or co.same_reading(witness, base, siglum):
        return 1.0
    return fuzz.ratio(key(witness), key(base)) / 100


def compound(first, second, word):
    """Does the witness's `word` hold two base words? The collation's `_merge` (both ends, the
    second of four letters at least), or its own other end: a particle of two or three letters
    (`hi`, `ti`, `ca`) that closes a word beginning like the first —`atikkhātamhi` for
    `atikhātaṃ hi`—, which `_merge` leaves out."""
    if _merge(first, second, word):
        return True
    a, b, x = key(first), key(second), key(word)
    return 2 <= len(b) <= 3 and len(x) > len(a) and x.endswith(b) \
        and fuzz.partial_ratio(a, x) >= 85 and not x.endswith(a)


COMPOUND = 5      # base words a compound of the witness may hold
JOINED = 0.92     # likeness of a compound to the base words joined


def joins(words, word):
    """Is the witness's `word` the base's `words` (2 to `COMPOUND`) joined? Their skeletons
    run together, almost letter for letter: `sahetukā ceva na ca hetū` → `sahetukācevanacahetū`."""
    if not 2 <= len(words) <= COMPOUND:
        return False
    return fuzz.ratio(key(''.join(str(w) for w in words)), key(word)) / 100 >= JOINED


def align(base, said, siglum):
    """How the witness's words (`said`) stand on the base's (`base`): `[(base words, witness
    words)]` in order, by position in each list —one of the two may be empty—."""
    n, m = len(base), len(said)
    cost = [[0.0] * (m + 1) for _ in range(n + 1)]
    how = [[None] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        cost[i][0], how[i][0] = i * GAP, 'omit'
    for j in range(1, m + 1):
        cost[0][j], how[0][j] = j * GAP, 'add'
    for i in range(1, n + 1):
        b = base[i - 1]
        for j in range(1, m + 1):
            best, way = cost[i - 1][j] + GAP, 'omit'
            if cost[i][j - 1] + GAP < best:
                best, way = cost[i][j - 1] + GAP, 'add'
            likeness = alike(said[j - 1], b, siglum)
            if likeness >= MATCH and cost[i - 1][j - 1] + 1 - likeness < best:
                best, way = cost[i - 1][j - 1] + 1 - likeness, 'same'
            for k in range(2, min(COMPOUND, i) + 1):     # one word for two to five
                if cost[i - k][j - 1] + FUSED < best and joins(base[i - k:i], said[j - 1]):
                    best, way = cost[i - k][j - 1] + FUSED, ('compound', k)
            if j > 1 and cost[i - 1][j - 2] + FUSED < best and co._merge(said[j - 2], said[j - 1], b):
                best, way = cost[i - 1][j - 2] + FUSED, 'divided'      # one word printed in two
            cost[i][j], how[i][j] = best, way
    out, i, j = [], n, m
    while i or j:
        way = how[i][j]
        if way == 'same':
            i, j, pair = i - 1, j - 1, ([i - 1], [j - 1])
        elif way == 'omit':
            i, pair = i - 1, ([i - 1], [])
        elif way == 'add':
            j, pair = j - 1, ([], [j - 1])
        elif isinstance(way, tuple):
            i, j, pair = i - way[1], j - 1, (list(range(i - way[1], i)), [j - 1])
        else:
            i, j, pair = i - 1, j - 2, ([i - 1], [j - 2, j - 1])
        out.append(pair)
    return out[::-1]


def _plan(base, said, siglum, report):
    """`({base word position: witness words}, compounds)` of a stretch —`base`:
    `[(position, word)]`—, or None when it is left as it is."""
    words = [w for _, w in base]
    # left as it is: long, silent (nothing to read again), or with more words than the base
    # can take (a passage written in full, text of another unit)
    if not words or len(words) > RUN or not said or len(said) - len(words) > AROUND:
        report[LEFT] = report.get(LEFT, 0) + 1
        return None
    plan, pending, prev, compounds = {}, [], None, []
    placed = set()
    for b, t in align(words, said, siglum):
        if b:
            placed.update(t)
        if not b:                                   # words without a base word: an addition
            if plan:
                plan[prev].extend(said[k] for k in t)      # they stay with the word they follow
            else:
                pending.extend(said[k] for k in t)
            continue
        group = [base[k][0] for k in b]
        for k, position in enumerate(group):
            plan[position] = [said[q] for q in t] if k == 0 else []
        if len(group) > 1:                          # a compound: its words stay in one row
            compounds.append(group)
        if pending and t:
            plan[group[0]][:0] = pending            # words that precede the first base word
            pending = []
        prev = group[-1]
    if pending or len(placed) != len(said):
        # a word of the witness that stands on no base word (`imaṃ` → `ime`): read again, it
        # would come out as an omission the witness does not make; the stretch stays as it is
        report[UNPLACED] = report.get(UNPLACED, 0) + 1
        return None
    keys = [key(w) for w in words]
    if len(set(keys)) != len(keys) or len(set(key(w) for w in said)) != len(said):
        # a word of the base or of the witness recurs in the stretch (`kammapilotikaṃ …
        # pubbakammapilotikaṃ`, a title said twice): the witness's word may go with either;
        # recorded, and the stretch left as CollateX put it
        report[REPEATED] = report.get(REPEATED, 0) + 1
        return None
    missing = [w for w, t in ((w, plan[p]) for p, w in base) if not t]
    spare = []
    if any(alike(w, b, siglum) >= MATCH for w in spare for b in missing):
        report[REORDERED] = report.get(REORDERED, 0) + 1
    return plan, compounds


def realign(rows, jb, witnesses, report):
    """Cut to one base word each the rows of the stretches that were read again."""
    from foureditions.alignment import sequences
    base, row_of, where, g = [], [], {}, 0
    for i, f in enumerate(rows):
        n = len(str(f[jb]).split())
        if n:
            where[i] = list(range(g, g + n))
            base += list(f[jb].split())
            row_of += [i] * n
            g += n
    global _plans
    plans, used, spans, pairs = {}, {}, [], set()
    for j, t in enumerate(witnesses):
        if j == jb:
            continue
        plan, used[j] = {}, set()
        said, said_row = [], []
        for i, f in enumerate(rows):
            ws = f[j].split()
            said += ws
            said_row += [i] * len(ws)
        # anchors: the witness's words that are the base's, in order (a word, not a row: rows
        # are the joint table's, and change with what another witness reads)
        anchors = sequences.blocks([str(w) for w in base], [str(w) for w in said])
        x0 = y0 = 0
        for x, y, n in [tuple(a) for a in anchors] + [(len(base), len(said), 0)]:
            run = list(range(x0, x))
            if run:
                found = _plan(list(enumerate(base[x0:x], x0)), said[y0:y], t, report)
                if found is not None:
                    plan.update(found[0])
                    for group in found[1]:        # a compound: its words stay in one row
                        spans.append((group[0], group[-1]))
                        pairs.update(zip(group, group[1:]))
                    used[j].update(row_of[k] for k in run)
                    used[j].update(said_row[k] for k in range(y0, y))
            for k in range(n):
                plan[x + k] = [said[y + k]]
            x0, y0 = x + n, y + n
        plans[j] = plan

    # The rows with base, in order. A compound may span rows: the rows it spans are one block.
    base_rows = [i for i in range(len(rows)) if i in where]
    number = {k: n for n, i in enumerate(base_rows) for k in where[i]}
    merge = list(range(len(base_rows)))

    def root(n):
        while merge[n] != n:
            n = merge[n]
        return n
    for first, last in spans:
        a, b = number[first], number[last]
        for n in range(a, b + 1):
            merge[root(n)] = root(a)
    block = {}
    for n, i in enumerate(base_rows):
        block.setdefault(root(n), []).append(i)

    # The rows without base: dropped when every witness that says something there was read
    # again; otherwise kept after the base row they follow, empty where it was.
    after, loose, last = {}, [], None
    for i, f in enumerate(rows):
        if i in where:
            last = i
            continue
        with_text = [j for j in range(len(witnesses)) if j != jb and str(f[j])]
        if all(i in used[j] for j in with_text):
            continue
        kept = [co.Text([]) if j != jb and i in used[j] else f[j] for j in range(len(witnesses))]
        (after.setdefault(last, []) if last is not None else loose).append(kept)

    out, cut, done = list(loose), 0, set()
    for n, i in enumerate(base_rows):
        if root(n) in done:
            continue
        done.add(root(n))
        rows_of_block = block[root(n)]
        words = [k for i2 in rows_of_block for k in where[i2]]
        others = [j for j in range(len(witnesses)) if j != jb]
        if all(str(rows[i2][j]) == str(rows[i2][jb]) for i2 in rows_of_block for j in others):
            new = [rows[i2] for i2 in rows_of_block]     # every witness reads the base
        elif not all(k in plans[j] for j in others for k in words):
            # some witness of these rows was not read again (a passage written in full): the rows
            # stay whole, and each witness that was read again gets its words in them
            new = [[rows[i2][j] if j == jb or not all(k in plans[j] for k in where[i2])
                    else co._tjoin(w for k in where[i2] for w in plans[j][k])
                    for j in range(len(witnesses))] for i2 in rows_of_block]
            cut += len(new)
        else:
            base_word = {k: w for i2 in rows_of_block for k, w in zip(where[i2], rows[i2][jb].split())}
            parts, part = [], []
            for k in words:
                if part and (part[-1], k) not in pairs:
                    parts.append(part)
                    part = []
                part.append(k)
            parts.append(part)
            new = [[co._tjoin(base_word[k] for k in part) if j == jb
                    else co._tjoin(w for k in part for w in plans[j][k])
                    for j in range(len(witnesses))] for part in parts]
            cut += len(new)
        out.extend(new)
        for i2 in rows_of_block:
            out.extend(after.get(i2, ()))
    if cut:
        report[CUT] = report.get(CUT, 0) + cut
    rows[:] = out
    _plans = plans


#: what the last collation found, for the measurement (the row steps get no report)
LAST = {}
#: `{witness: {base word (numbered from the start of the unit): witness words}}` the prototype
#: read, for the measurement: the correspondences, before any grouping into entries
CORRESPONDENCES = {}
SHIFT = 0           # base words before the block being collated (set around `collate._collate`)


@contextlib.contextmanager
def correspondences_first():
    """The collation reads each witness's words against the base's before its row steps, and
    `_coherence` takes a compound closed by a short particle for what it is."""
    original, merge = co._merge_orphans, co._merge

    def first(rows, jb, witnesses):
        found = {}
        realign(rows, jb, witnesses, found)
        for j, t in enumerate(witnesses):
            if j != jb:
                CORRESPONDENCES.setdefault(t, {}).update(
                    {k + SHIFT: [str(w) for w in v] for k, v in _plans[j].items()})
        for k, v in found.items():
            LAST[k] = LAST.get(k, 0) + v
        return original(rows, jb, witnesses)
    co._merge_orphans, co._merge = first, compound
    try:
        yield
    finally:
        co._merge_orphans, co._merge = original, merge
