"""F2 of docs/planes/PLAN-consulta-independiente.md: every claim tipitaka.app shows, checked against
the copies through `foureditions.consulta` (never the collation).

For each note of `research/consulta/notas-web.jsonl` (F0) and each witness of its card that has a
consultable copy and a scan key (Eᵉ, Cᵉ, Sᵉ; Kᵉ from the importer's files, `notas-importador.jsonl`,
since the site does not show it), three answers, each on its own:

  alignment  the reader's context of the note (four words before the underlined lemma, four after)
             looked for, in that order, on the cited page of the witness and its neighbours:
               unico      found at one place (the site is fixed); with only two words on each side
                          when four are not found (`ctx` says which)
               repetido   found at several places (a repeated formula: the site is not fixed)
               no_hallado neither four nor two words on each side are found in that order
  content    what the copy carries between the two contexts, by letters, against what the card says
             the witness reads (`''` for an omission; for an addition, `Cᵉ inserts X`, only X: the
             copy must carry X's letters right before the context after, whatever it writes for
             the lemma; `kind` is then `adicion`):
               concuerda  at the one place, or at every repeated place
               en_alguna  repeated: at some of the places, not at all
               abrevia    the copy carries an abbreviation mark there (`…pe…`)
               notacion   what the copy carries differs from the card only by the spelling of
                          the niggahīta at a junction (`kiṃ nu`/`kinnu`, `evañhi`/`evaṃhi`, a
                          final `ṃ` written `n`/`ñ`) or by a doubled consonant (`notation`);
                          neither a concordance nor a discrepancy
               borde      what the copy carries is the card's reading cut or prolonged at one
                          edge: the context's last or first word is joined to the lemma in the
                          copy (sandhi, another word division), so letters cannot tell where the
                          lemma starts; not a discrepancy, not a concordance
               discrepa   at no place where the context is found
               sin_respuesta  the context is not found
             `ctx` ends in `t` when the context was found as the witness writes it: the base's
             words replaced by what the witness's other notes of the file say it reads there
             (`witness_context`); otherwise the reader's context, which is the base's text
  page       the page where the context was found is the cited one (`si`), a neighbour (`vecina`),
             or nothing was found (`-`)

Nothing here is "true": these are concordances between what the site shows and what the copy
carries, by a road that shares with the collation only the copies and their notation.

    python -m foureditions.consulta.check [IN.jsonl] [OUT.tsv] [WITNESSES, e.g. Ke]
"""
from __future__ import annotations

import bisect
import csv
import re
import json
import os
import sys
import time
from collections import Counter

from foureditions import consulta as C

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
IN = os.path.join(ROOT, 'research', 'consulta', 'notas-web.jsonl')
OUT = os.path.join(ROOT, 'research', 'consulta', 'resultados.tsv')
FIELDS = ('file', 'line', 'word', 'n', 'witness', 'kind', 'key', 'alignment', 'ctx', 'places',
          'content', 'page', 'card', 'copy')


def _sites(loc: dict, before: str, after: str):
    """The places the context is found at: four words a side, else two."""
    for ctx, (b, a) in (('4', (before, after)),
                        ('2', (' '.join(before.split()[-2:]), ' '.join(after.split()[:2])))):
        if not b or not a:
            continue
        hits = C.between(loc['edition'], loc['volume'], loc['page'], b, a)
        if hits:
            return ctx, hits
    return '', []


_HOMORGANIC = re.compile(r'ñ(?=[cj])|ṇ(?=[ṭḍ])|n(?=[td])')


def same(t: str) -> str:
    """Letters (from `C.letters`, where `ṅ` and `ṃ` are already `m`) with the nasal homorganic
    to the stop after it written `m`, as `ṃ`: `-ānañca` = `-ānaṃca`, `kiñci` = `kiṃci`, `santo` =
    `saṃto`. Only the homorganic nasal: `ṇt` against `nt` stays a difference (the wider rule of
    `cst_links.same_letters` hid 5 of 300 planted letter changes in F3). One letter for one
    letter, so positions do not move."""
    return _HOMORGANIC.sub('m', t)


_NOTATION = [(re.compile(r'my'), 'ññ'),          # ṃy = ññ
             (re.compile(r'mn'), 'nn'),          # kiṃ nu = kinnu
             (re.compile(r'ñh'), 'mh'),          # evañhi = evaṃhi
             (re.compile(r'[nñ]$'), 'm'),        # a final niggahīta written n/ñ: dadhiñ (ca)
             (re.compile(r'([^aāiīuūeo])\1'), r'\1'),  # a doubled consonant counts once
             (re.compile(r'[aā]{2}'), 'ā'),      # vowels of one quality fused at a junction:
             (re.compile(r'[iī]{2}'), 'ī'),      # mā āyasmā = māyasmā,
             (re.compile(r'[uū]{2}'), 'ū')]      # bhagavatā āvuso = bhagavatāvuso


def notation(t: str) -> str:
    """`same(t)` with the spellings of the niggahīta at a junction and the doubled consonant
    folded. Letters alone cannot see where a word ends inside a reading, so the doubled consonant
    is folded everywhere, not only at the junction: a difference this explains is reported as
    `notacion`, never as `concuerda`. Two vowels of one quality side by side are the junction of
    two words written apart (`mā āyasmā`) and count as the long one written together (`māyasmā`);
    inside a Pāli word they do not stand side by side."""
    t = same(t)
    for rx, to in _NOTATION:
        t = rx.sub(to, t)
    return t


_MARKS = {'pe', 'pa', 'la'}        # the reader's own abbreviation mark, romanised as a word


def _clean(context: str) -> str:
    return ' '.join(w for w in context.split() if w not in _MARKS)


def addition_of(note: dict, witness: str):
    """What the card says `witness` adds after the lemma (`Cᵉ inserts sa pā` → `sa pā`), or None
    when the witness's clause is not an addition. Read from the card's text, clause by clause."""
    sig = witness[0] + 'ᵉ'
    t = (note.get('text') or '').split(']', 1)[-1]
    t = re.sub(r'^\s*\d+\s+', '', t)
    for clause in t.split(';'):
        m = re.match(r'\s*((?:[A-Z]\S*\s+)+)inserts\s+(.+?)\s*$', clause)
        if m and sig in m.group(1).split():
            return m.group(2)
    return None


def _one_side(loc: dict, before: str, after: str, want: str, sides=('antes', 'despues')):
    """Only one side of the context is in the copy (the other carries another variant, or the
    witness spells it otherwise): the reading must follow `before` (or precede `after`) letter
    for letter. Returns `(side, places, places that agree)`; only for readings."""
    win, s, owner = C._indexed(loc['edition'], loc['volume'], loc['page'], 1)
    s, want = same(s), same(want)
    for side, ctx in (('antes', ' '.join(before.split()[-2:])), ('despues', ' '.join(after.split()[:2]))):
        if side not in sides:
            continue
        k = same(C.letters(ctx)[0])
        if not k:
            continue
        at = [m.start() for m in re.finditer('(?=%s)' % re.escape(k), s)]
        if not at:
            continue
        if side == 'antes':
            ok = [i for i in at if s.startswith(want, i + len(k))]
        else:
            ok = [i for i in at if i >= len(want) and s[i - len(want):i] == want]
        return side, at, ok, win, owner
    return None


def _without_lemma_head(before: str, note: dict) -> str:
    """The reader sometimes underlines only the end of the lemma (it cuts a final `ti`/`nti`
    into a word of its own, or a long compound): then the rest of the lemma is in `before`, and
    what lies between the contexts would be only part of the reading. Those words are taken out
    of `before`, so that the lemma lies whole between the contexts."""
    lem = C.letters(note.get('lemma') or '')[0]
    shown = C.letters(note.get('shown_lemma') or '')[0]
    if not lem or not shown or lem == shown or not lem.endswith(shown):
        return before
    head = lem[:-len(shown)]
    words = before.split()
    taken = ''
    while words and len(taken) < len(head):
        taken = C.letters(words[-1])[0] + taken
        words.pop()
    return ' '.join(words) if taken == head else before


def witness_context(note: dict, witness: str, neighbours: list):
    """The reader's context as the witness writes it: the words of the base that another note of
    the same card's file says this witness reads otherwise are replaced by that reading (`''` for
    an omission). `neighbours`: the file's notes, `(first, last, reading, verb)` of this witness,
    positions among the reader's words. A note that only partly covers the context cuts it there
    (the words beyond are dropped). Returns `(before, after)`, or None when nothing changes."""
    pos, ln = note.get('pos'), note.get('len') or 1
    if pos is None:
        return None
    first = pos - ln + 1
    b_words = (note['before'] or '').split()
    a_words = (note['after'] or '').split()
    b_pos = list(range(first - len(b_words), first))
    a_pos = list(range(pos + 1, pos + 1 + len(a_words)))
    changed = False

    def apply(words, poss, side):
        nonlocal changed
        out = list(zip(poss, words))
        for f, l, rd, verb in neighbours:
            if l < poss[0]:
                continue
            if f > poss[-1]:
                break
            inside = [i for i, (p, _) in enumerate(out) if f <= p <= l]
            if not inside:
                continue
            new = '' if verb in ('absent', 'omits') else rd
            if f >= poss[0] and l <= poss[-1]:
                k = inside[0]
                out[k:inside[-1] + 1] = [(f, new)]
            elif side == 'before':            # cut on the far side: keep what is nearer the lemma
                out = out[inside[-1] + 1:]
            else:
                out = out[:inside[0]]
            changed = True
        return ' '.join(w for _, w in out if w)

    nb = apply(b_words, b_pos, 'before') if b_words else ''
    na = apply(a_words, a_pos, 'after') if a_words else ''
    return (nb, na) if changed else None


def _edge(want: str, got: str) -> bool:
    """`got` is `want` cut or prolonged at one edge, by letters, with or without the nasal rule
    (a cut nasal has no stop after it: `ogāhañ` against `ogāhañca`)."""
    if not got:
        return False
    for w, g in ((want, got), (same(want), same(got))):
        if w.startswith(g) or w.endswith(g) or g.startswith(w) or g.endswith(w):
            return True
    return False


def check_claim(note: dict, witness: str, reading: str, verb: str, key: str,
                neighbours: list = ()) -> dict:
    loc = C.locate(witness, key)
    want = '' if verb in ('absent', 'omits') else C.letters(reading)[0]
    added = None if verb in ('absent', 'omits') else addition_of(note, witness)
    if added is not None:
        # an addition claims what is added, not the lemma (which the card gives in the base's
        # spelling): the copy must carry the added letters right before the context after
        added = C.letters(added)[0] or None
    before, after = _clean(note['before'] or ''), _clean(note['after'] or '')
    before = _without_lemma_head(before, note)
    ctx, hits = '', []
    wc = witness_context(note, witness, neighbours) if neighbours else None
    if wc:
        wb, wa = _without_lemma_head(_clean(wc[0]), note), _clean(wc[1])
        ctx, hits = _sites(loc, wb, wa)
        if hits:
            ctx += 't'                        # found with the witness's own context
            before, after = wb, wa
    if not hits:
        ctx, hits = _sites(loc, before, after)
    row = {k: note.get(k) for k in ('file', 'line', 'word', 'n')}
    row.update(witness=witness, kind='omision' if verb in ('absent', 'omits') else
               'adicion' if added else 'lectura', key=key, ctx=ctx, places=len(hits), card=want)
    if not hits:
        # an addition by one side: what is added before the context after; failing that, the
        # whole card's reading after the context before, as for any reading
        if added:
            tries = [_one_side(loc, before, after, added, ('despues',)),
                     _one_side(loc, before, after, want, ('antes',))]
            tries = [t for t in tries if t]
            one = next((t for t in tries if t[2]), tries[0] if tries else None)
        else:
            one = _one_side(loc, before, after, want) if want else None
        if one:
            side, at, ok, win, owner = one
            row.update(ctx='1' + side[0], places=len(at),
                       alignment='unico' if len(at) == 1 else 'repetido',
                       content=('concuerda' if len(ok) == len(at) else 'en_alguna') if ok
                       else 'sin_respuesta', copy='')
            ref = (ok or at)[0]
            row['page'] = 'si' if win[owner[min(ref, len(owner) - 1)]][0] == loc['page'] else 'vecina'
            return row
        row.update(alignment='no_hallado', content='sin_respuesta', page='-', copy='')
        return row
    row['alignment'] = 'unico' if len(hits) == 1 else 'repetido'
    want_s = same(want)
    if added:
        tail = same(added)
        # what stands before the added letters is the lemma as the witness writes it; an
        # abbreviation mark there is not passed over: the copy abbreviates where the claim stands
        # and it is about as long as the card's lemma (a short addition, `ti`, `vā`, also ends
        # a long stretch that has nothing to do with the note)
        lemma_len = len(want) - len(added)

        def carries(h):
            b = h['between']
            head = b[:len(b) - len(tail)]
            return (same(b).endswith(tail) and C.ABBREVIATION not in head
                    and lemma_len / 2 <= len(head) <= lemma_len * 1.5 + 3)
        good = [h for h in hits if carries(h)]
    else:
        good = [h for h in hits if same(h['between']) == want_s]
    if good:
        row['content'] = 'concuerda' if len(good) == len(hits) else 'en_alguna'
    elif any(C.ABBREVIATION in h['between'] for h in hits):
        row['content'] = 'abrevia'
    elif want and any(h['between'] and notation(h['between']) == notation(want) for h in hits):
        row['content'] = 'notacion'
    elif want and any(_edge(want, h['between']) for h in hits):
        row['content'] = 'borde'
    else:
        row['content'] = 'discrepa'
    ref = (good or hits)[0]
    row['page'] = 'si' if ref['page'] == loc['page'] else 'vecina'
    row['copy'] = ref['between'][:80]
    return row


def neighbour_index(notes) -> dict:
    """(file, witness) → sorted `(first, last, reading, verb, id(note))` of the file's notes."""
    by_file = {}
    for x in notes:
        if x.get('pos') is None:
            continue
        for wit, rd, verb in x['readings']:
            by_file.setdefault((x['file'], wit), []).append(
                (x['pos'] - (x.get('len') or 1) + 1, x['pos'], rd, verb, id(x)))
    for v in by_file.values():
        v.sort()
    return by_file


def neighbours_of(by_file: dict, note: dict, wit: str, reach: int = 40) -> list:
    nb = []
    lst = by_file.get((note['file'], wit))
    if lst and note.get('pos') is not None:
        i = bisect.bisect_left(lst, (note['pos'] - reach,))
        while i < len(lst) and lst[i][0] <= note['pos'] + reach:
            if lst[i][4] != id(note):
                nb.append(lst[i][:4])
            i += 1
    return nb


def main(src: str = IN, out: str = OUT, only: str = ''):
    t, n = time.time(), 0
    tally = Counter()
    notes = [json.loads(line) for line in open(src, encoding='utf-8')]
    by_file = neighbour_index(notes)
    with open(out, 'w', encoding='utf-8', newline='') as fo:
        w = csv.DictWriter(fo, fieldnames=FIELDS, delimiter='\t')
        w.writeheader()
        for note in notes:
            for wit, reading, verb in note['readings']:
                key = (note.get('facs') or {}).get(wit)
                if only and wit not in only.split(','):
                    continue
                if wit not in C.WITNESS or not key:
                    tally['sin_consulta', wit] += 1
                    continue
                nb = neighbours_of(by_file, note, wit)
                row = check_claim(note, wit, reading, verb, key, nb)
                w.writerow(row)
                tally[row['alignment'], row['content']] += 1
                n += 1
                if n % 20000 == 0:
                    print(n, round(time.time() - t), 's', flush=True)
    print(n, 'afirmaciones en', round(time.time() - t), 's')
    for k, v in sorted(tally.items(), key=lambda kv: -kv[1]):
        print(' ', k, v)


if __name__ == '__main__':
    main(*sys.argv[1:4])
