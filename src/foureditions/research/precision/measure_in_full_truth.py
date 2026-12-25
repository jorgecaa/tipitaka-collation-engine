"""How many `in full` of Cᵉ are true? Measured on fabricated editions (docs/PLAN-peyyalas-ce.md,
phase 4, point 3; 2026-12-23).

`ground_truth.fabricate(norm=True)` makes two passages of 4–8 words per unit, and every edition
writes them: real ones run from 1 word to 1,152, Cᵉ writes alone in 134 of 208 places, and one in
three is written in part. Here the VRI's text of a unit loses several passages, with the lengths
measured on Cᵉ (`in_full_ce*.tsv`), and each edition does one of these at the mark:

    whole      writes the passage
    head       writes its beginning, and there puts its own mark
    inside     writes it with a mark of its own in the middle, and part left out
    same       abbreviates where the VRI does

Half of the passages begin with words the unit has elsewhere, where there are any: formulas are
what misleads. The other changes are those of `ground_truth.fabricate`, with its rates, also
beside the marks; inside the passages, only other spellings. The editions so made go through the
collation (`ground_truth.passes`); each `in full` of Cᵉ is compared with what was written, and
`verification/in_full.py` is asked of it.

**True**: at that mark Cᵉ goes on writing, the note gives the beginning it has, and says rightly
whether it is the whole or a part. **The length** is counted apart.

    python -m foureditions.research.precision.measure_in_full_truth [--procesos 4]

Two sets of units, those of `calibration` (`SAMPLE`, to set a table with; `HELD_OUT`, to judge
it), and a third, `fresh` (`in_full_truth_fresh.txt`), drawn before it was measured, for what was
changed after looking at the other two (`--off SWITCH` turns the change off). `--edition Se` (or `Ke`, `Ee`)
asks the same of another edition, with the lengths measured on Cᵉ; the result of 2026-12-25, of 548 books each, is
`in_full_truth_other_editions.json`. Writes `research/precision/in_full_truth.tsv` and `_summary.json`. **The table of
reliability is not touched**, nor `ground_truth`. Named `measure_` to stay outside the
collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import multiprocessing
import os
import random
import time

from foureditions.research.precision.measure_gate_divisions import _collate, _table
from foureditions.research.precision.measure_in_full import _letters, _share
from foureditions.research.precision.measure_pts_start import OUT_DIR
from foureditions.verification import in_full

SITE = 'Ce'                 # `--edition`
SHEETS = {'Ce': 'bjt', 'Se': 'se', 'Ke': 'ke', 'Ee': 'pts'}
FRESH_SEEDS = (11, 12, 13)
WORDS_PER_PASSAGE = 250     # of the base, one passage; from 2 to MOST in a unit
MOST = 8
SHORTEST = 4                # words of a passage (the plan's)
PART_OF_UNIT = 0.4          # of the unit, the most that one passage takes
FORMULA = 0.5               # passages sought where their first words are also elsewhere
KINDS = (('whole', .50), ('head', .13), ('inside', .12), ('same', .25))
ALONE = 134 / 208           # places where Cᵉ writes and no other edition does
APART = 12                  # words between two marks
COLUMNS = ['set', 'unit', 'seed', 'position', 'said', 'written', 'true', 'why', 'words said',
           'words written', 'alone', 'formula', 'routes', 'start of the passage']


def lengths() -> list:
    """The lengths measured on Cᵉ, of `SHORTEST` words or more."""
    out = []
    for name in ('in_full_ce.tsv', 'in_full_ce_control.tsv'):
        with open(os.path.join(OUT_DIR, name), encoding='utf-8', newline='') as fh:
            out += [int(r['words']) for r in csv.DictReader(fh, delimiter='\t')]
    return sorted(x for x in out if x >= SHORTEST)


def _cut(words: list, rng, sizes: list) -> list:
    """`[(start, end, formula?)]` of the passages taken out of the unit, apart from each other."""
    n, seen = len(words), collections.Counter(tuple(words[i:i + 3]) for i in range(len(words) - 2))
    out = []
    wanted = [min(rng.choice(sizes), int(PART_OF_UNIT * n))
              for _ in range(max(2, min(MOST, n // WORDS_PER_PASSAGE)))]
    if n >= 2500:                           # the long ones are 1 % of the real: one where it fits
        wanted[0] = min(rng.choice([x for x in sizes if x > 150]), int(PART_OF_UNIT * n))
    for size in sorted(wanted, reverse=True):
        if size < SHORTEST:
            continue
        sites = [i for i in range(3, n - size - 3)
                 if all(i + size + APART <= a or b + APART <= i for a, b, _ in out)]
        again = [i for i in sites if seen[tuple(words[i:i + 3])] > 1]
        formula = bool(again) and rng.random() < FORMULA
        if sites:
            i = rng.choice(again if formula else sites)
            out.append((i, i + size, formula))
    return sorted(out)


def _written(passage: list, kind: str, rng, truth, rate: float) -> tuple:
    """(the text an edition has at the mark, its words without marks, those left out)."""
    if kind == 'same':
        return ['…pe…'], [], len(passage)
    own = [(truth._respell(w, rng) or w) if rng.random() < rate else w for w in passage]
    if kind == 'head':
        own = own[:rng.randint(1, len(own) - 1)]
        return own + ['…pe…'], own, len(passage) - len(own)
    if kind == 'inside':
        a = rng.randint(1, len(own) - 2)
        b = rng.randint(a + 1, len(own) - 1)
        return own[:a] + ['…pe…'] + own[b:], own[:a] + own[b:], b - a
    return own, own, 0


def fabricated(uid: str, base: str, seed: int, neighbours: tuple, truth) -> tuple:
    """The book, and what each edition writes at each mark: `{k: {'formula', siglum: …}}`, with
    `k` the base's words before the mark."""
    rng, words = random.Random(f'{uid}|{seed}|in full'), base.split()
    cuts = _cut(words, rng, lengths())
    short, marks, last = [], [], 0
    for a, b, formula in cuts:
        short += words[last:a]
        marks.append((len(short), words[a:b], formula))
        last = b
    short += words[last:]
    book = truth.fabricate(uid, ' '.join(short), seed=seed, vecinos=neighbours)
    at = {k for k, _, _ in marks}
    changes = [c for c in book.alterations if not any(c.desde < k < c.hasta for k in at)]
    record, extra = {}, collections.defaultdict(dict)
    for k, passage, formula in marks:
        kind = rng.choices([x for x, _ in KINDS], [p for _, p in KINDS])[0]
        record[k] = {'formula': formula, 'size': len(passage)}
        others = [s for s in book.witnesses if s != SITE]
        with_it = [] if kind != 'same' and rng.random() < ALONE else rng.sample(
            others, rng.randint(1, len(others)))
        for s in book.witnesses:
            what = kind if s == SITE else 'whole' if s in with_it else 'same'
            text, own, _ = _written(passage, what, rng, truth, truth.RATES[s]['respelling'])
            extra[s][k] = text
            record[k][s] = {'kind': what, 'words': own}
    witnesses = {}
    for s in book.witnesses:
        mine = sorted((c for c in changes if c.witness == s
                       and c.tipo not in ('sobrante', 'sobrante_pegado')), key=lambda c: c.desde)
        out, cursor = [], 0
        starts = collections.defaultdict(list)
        for c in mine:
            starts[c.desde].append(c)
        while cursor <= len(short):
            if cursor in extra[s]:
                out += extra[s][cursor]
            if cursor == len(short):
                break
            c = next((x for x in starts[cursor] if x.hasta > cursor), None)
            if c is None:
                out.append(short[cursor])
                cursor += 1
                continue
            out += ['…pe…'] if c.tipo == 'abreviacion' else c.lectura.split()
            cursor = c.hasta
        n = truth.SURPLUS.get(s, 0)
        if n:
            out = neighbours[0].split()[-n:] + out + neighbours[1].split()[:n]
        witnesses[s] = ' '.join(out)
    marked = list(short)
    for k in at:
        marked[k - 1] += '…pe…'
    return truth.Book(unit=uid, base=' '.join(marked), witnesses=witnesses,
                      alterations=tuple(changes), semilla=seed), record


def _judged(v, reading: str, partial: bool, note: dict | None) -> tuple:
    """(is it true?, why not) of the `in full` of Cᵉ in `v`, against what was written there."""
    said = 'partial' if partial else 'true'
    mine = (note or {}).get(SITE)
    if not mine:
        return False, 'no mark of the base there'
    if mine['kind'] == 'same':
        return False, 'it abbreviates there'
    passage = reading.split()[len(v.base.split()):]
    if passage[:3] != mine['words'][:3]:
        return False, 'the passage begins otherwise'
    if (said == 'true') != (mine['kind'] == 'whole'):
        return False, 'whole and part confused'
    return True, ''


def one(job: tuple) -> tuple:
    group, uid, seed = job
    co = _collate()
    from foureditions.verification import ground_truth as truth
    try:
        U = co._units()
        k = co.locate(U, uid)
        base = co._for_collation(co.aparato(U, k)[0] or '')
        book, record = fabricated(uid, base, seed, truth._neighboring(U, k), truth)
        sheets = truth.sheets_of(book)
        pages = [t for _, t in sheets[co.ADDRESS_SHEETS + SHEETS[SITE]]]
        notes = truth.passes(book, sheets).printed_items
    except Exception as e:
        return [], collections.Counter(), f'{uid} {seed}: {type(e).__name__}: {e}'
    marked = co.text_with_marks(book.base, book.base)
    at = [n for n, w in enumerate(marked) if w != co._SENTINEL]
    rows, told = [], set()
    for v in notes:
        if SITE not in co.written_out(v):
            continue
        reading, partial, extent = co.written_out(v)[SITE]
        note = record.get(v.position)
        true, why = _judged(v, reading, partial, note)
        if true:
            told.add(v.position)
        p, n = at[v.position - 1] + 1, len(v.base.split())
        e = p
        while e < len(marked) and marked[e] == co._SENTINEL:
            e += 1
        passage = reading.split()[n:]
        first, last = (int(str(extent.get(x, '')).rpartition(':')[2] or 0) for x in ('from', 'to'))
        claim = {'before': _letters(marked[max(0, p - 2 * in_full.SPAN):p], co._SENTINEL),
                 'after': _letters(marked[e:e + 2 * in_full.SPAN], co._SENTINEL),
                 'start': [in_full.ve.letters(w) for w in passage[:in_full.SIDE]],
                 'words': len(passage)}
        page = in_full.words_of(' '.join(pages[max(0, first - 2):last + 1])) if first and last else None
        r = in_full.routes(claim, page) if page else dict.fromkeys(in_full.ROUTES, False)
        mine = (note or {}).get(SITE) or {}
        rows.append(dict(zip(COLUMNS, (
            group, uid, seed, v.position, 'partial' if partial else 'true',
            mine.get('kind', ''), 'yes' if true else 'no', why, len(passage),
            len(mine.get('words') or ()),
            'yes' if note and not any(note[s]['kind'] == 'whole' for s in ('Se', 'Ke', 'Ee', 'Ce')
                                      if s in note and s != SITE) else 'no',
            'yes' if (note or {}).get('formula') else 'no',
            ' '.join(k for k in in_full.ROUTES if r[k]), ' '.join(passage[:8])))))
    made = collections.Counter()
    for p, note in record.items():
        made[note[SITE]['kind']] += 1
        if note[SITE]['kind'] != 'same':
            made['written'] += 1
            made['told'] += p in told
    return rows, made, None


def _size(n: int) -> str:
    return '1-3 words' if n <= 3 else '4-20 words' if n <= 20 else '21-150 words' if n <= 150 \
        else 'over 150 words'


def summary(rows: list) -> dict:
    out = {}
    passed = lambda r: len(r['routes'].split()) >= in_full.NEEDED            # noqa: E731
    keys = [('all', lambda r: True), ('said true', lambda r: r['said'] == 'true'),
            ('said partial', lambda r: r['said'] == 'partial'),
            ('alone', lambda r: r['alone'] == 'yes'), ('not alone', lambda r: r['alone'] == 'no'),
            ('formula', lambda r: r['formula'] == 'yes'),
            *((s, lambda r, s=s: _size(r['words said']) == s)
              for s in ('1-3 words', '4-20 words', '21-150 words', 'over 150 words'))]
    for key, test in keys:
        here = [r for r in rows if test(r)]
        ok = [r for r in here if passed(r)]
        true = lambda rs: sum(r['true'] == 'yes' for r in rs)                # noqa: E731
        out[key] = {'said, true': _share(true(here), len(here)),
                    'borne out, true': _share(true(ok), len(ok)),
                    'borne out, true and length exact': _share(sum(
                        r['true'] == 'yes' and r['words said'] == r['words written'] for r in ok), len(ok)),
                    'true ones borne out': _share(true(ok), true(here)),
                    'borne out, length exact': _share(
                        sum(r['words said'] == r['words written'] for r in ok), len(ok))}
    out['why false'] = dict(collections.Counter(r['why'] for r in rows if r['true'] == 'no'))
    out['why false, borne out'] = dict(collections.Counter(
        r['why'] for r in rows if r['true'] == 'no' and passed(r)))
    return out


def main() -> None:
    global SITE
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--procesos', type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument('--semillas', type=int, default=5, help='books per unit of the judging set')
    ap.add_argument('--set', choices=('setting', 'judging', 'fresh'))
    ap.add_argument('--off', action='append', default=[], help='a switch of `collate` to turn off')
    ap.add_argument('--edition', choices=tuple(SHEETS), default=SITE)
    a, t0 = ap.parse_args(), time.time()
    SITE = a.edition
    from foureditions.verification import calibration as cal
    jobs = [('setting', u, s) for s in cal.SEEDS for u in (*cal.SAMPLE, *cal.SAMPLE_OTHER)]
    jobs += [('judging', u, s) for s in range(cal.HELD_OUT_SEED, cal.HELD_OUT_SEED + a.semillas) for u in cal.HELD_OUT]
    if a.set == 'fresh':
        with open(os.path.join(OUT_DIR, 'in_full_truth_fresh.txt'), encoding='utf-8') as fh:
            fresh = [x.strip() for x in fh if x.strip() and not x.startswith('#')]
        jobs = [('fresh', u, s) for s in FRESH_SEEDS for u in fresh]
    jobs = [j for j in jobs if a.set in (None, j[0])]
    co = _collate()
    for switch in a.off:
        assert getattr(co, switch) is True, switch
        setattr(co, switch, False)
    U = co._units()
    size = {u: len(co.complete_vri_text(U, co.locate(U, u)) or '') for u in {j[1] for j in jobs}}
    longest = sorted(jobs, key=lambda j: -size[j[1]])
    with multiprocessing.get_context('fork').Pool(a.procesos) as pool:
        got = dict(zip(longest, pool.imap(one, longest, chunksize=1)))
    rows = [r for j in jobs for r in got[j][0]]
    name = 'in_full_truth' + (f'_{SITE}' if SITE != 'Ce' else '') + (f'_{a.set}' if a.set else '') + ''.join(f'_without_{x}' for x in a.off)
    _table(os.path.join(OUT_DIR, f'{name}.tsv'), COLUMNS, rows)
    out = {'errors': [got[j][2] for j in jobs if got[j][2]]}
    for group in ('setting', 'judging', 'fresh'):
        made = sum((got[j][1] for j in jobs if j[0] == group), collections.Counter())
        if made:
            out[group] = {'fabricated': dict(made), 'written and told rightly':
                          _share(made['told'], made['written']),
                          **summary([r for r in rows if r['set'] == group])}
    with open(os.path.join(OUT_DIR, f'{name}_summary.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    print(f'{len(jobs)} books, {time.time() - t0:.0f} s')


if __name__ == '__main__':
    main()
