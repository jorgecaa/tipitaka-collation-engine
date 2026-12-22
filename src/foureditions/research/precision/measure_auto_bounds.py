"""The automatic bounds (`collate.AUTO_BOUNDS`, `alignment.bounds`) measured on units their rules
were not tuned on (docs/PLAN-localizacion.md, phase 3; 2026-12-22).

The rules were tuned on two samples of the units out of quarantine: one in ten from the first
(`tuned_edges`, 626 units), one in forty from the fifth (`tuned_claims`, 156). The new sample is
one in ten from the third, without those two nor the units the two plans name. Of each Eᵉ and Cᵉ
text, as it enters the collation (after the gate, the manual window and the trailing titles), with
the switch off and on:

- **edges**, as phase 0 of docs/PLAN-alineador-de-limites.md measured them: the first run of
  `MIN_RUN` words the text shares with the first (last) `HEAD` words of the base; its place in the
  text less its place in the base. Positive: words of another unit; negative: words missing;
- **words of its own lost**, a test that does not use the edge words alone: three words running
  of the base that are in what the bounds take away and nowhere in what they keep. Each is
  written out, to be read;
- **pairs lost**, a second test, for a unit that repeats itself: the words of the base that have
  their like in the text, in order, before the cut and not after it. Not taken for a base or a
  text of more than `PAIRS_MOST` words (left empty);
- the **claims** of ALL the editions, composed as the regeneration composes them, that leave
  (`-`) or come (`+`).

    python -m foureditions.research.precision.measure_auto_bounds [--procesos 3] [--muestra nueva|bordes|todas]
        [--sin-notas] [--unidades …]

Writes `research/precision/auto_bounds.tsv`, `auto_bounds_claims.tsv` and
`auto_bounds_summary.json`; for the other samples, their name added; with `--unidades`, `-subset`.
Collates in memory; nothing is written to the published XML. **Named `measure_`** to stay outside
the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import json
import multiprocessing
import os
import re
import time
import unicodedata

from foureditions.config.runtime import project_path
from foureditions.research.precision.measure_gate_divisions import (
    WAYS, _claim_order, _collate, _table, composed, switched, table_sha256)
from foureditions.research.precision.measure_pts_start import CLAIM_COLUMNS, output

SWITCH = 'AUTO_BOUNDS'
HEAD, REACH, MIN_RUN = 40, 250, 3
#: units the two plans name: their rules were written on them
NAMED_IN = ('PLAN-alineador-de-limites.md', 'PLAN-localizacion.md')
#: the new sample as first drawn, one unit a line: the plan now names the units it was found to
#: damage, and drawing it again would leave them out
SAMPLE = project_path('research', 'precision', 'auto_bounds_sample.txt')
COLUMNS = ['unit', 'edition', 'base', 'window', 'kept off', 'kept on', 'start off', 'start on',
           'end off', 'end on', 'out before', 'out after', 'in before', 'in after', 'own lost',
           'pairs lost', 'text']


def tuned_edges(co) -> list:
    return [u['id'] for u in co._units() if not co.in_quarantine(u)][::10]


def tuned_claims(co) -> list:
    from foureditions.apparatus.collated import WITHOUT_REVIEWER
    return [u['id'] for u in co._units()
            if u['id'] not in WITHOUT_REVIEWER and not co.in_quarantine(u)][5::40]


def named(co) -> set:
    text = ''
    for f in NAMED_IN:
        with open(project_path('docs', f), encoding='utf-8') as fh:
            text += fh.read()
    return {u['id'] for u in co._units()
            if re.search(r'(?<![\w.])' + re.escape(u['id']) + r'(?![\w-]|\.\d)', text)}


def sample(co, which: str) -> list:
    out = [u['id'] for u in co._units() if not co.in_quarantine(u)]
    if which == 'todas':
        return out
    if which == 'bordes':
        return out[::10]
    if os.path.exists(SAMPLE):
        with open(SAMPLE, encoding='utf-8') as fh:
            return fh.read().split('\n')[:-1]
    seen = set(tuned_edges(co)) | set(tuned_claims(co)) | named(co)
    return [u for u in out[3::10] if u not in seen]


def _fold(w: str) -> str:
    return re.sub(r'[^a-zāīūṃṅñṭḍṇḷ]', '',
                  unicodedata.normalize('NFC', str(w).lower()).replace('ṁ', 'ṃ'))


def edge(base: list, text: list):
    """Place in `text` less place in `base` of the first run they share, or None."""
    b, t = [_fold(x) for x in base[:HEAD]], [_fold(x) for x in text[:REACH]]
    for m in difflib.SequenceMatcher(None, b, t, autojunk=False).get_matching_blocks():
        if m.size >= MIN_RUN:
            return m.b - m.a
    return None


#: words of base or text above which `pairs lost` is not taken: its cost grows with their product
PAIRS_MOST = 20000


def pairs_lost(base: list, off: list, on: list):
    """How many base words are paired in order with `off` beyond those paired with `on`."""
    if max(len(base), len(off), len(on)) > PAIRS_MOST:
        return None
    form = lambda ws: [re.sub(r'(.)\1', r'\1', _fold(w)).rstrip('ṃm') for w in ws]
    b = form(base)
    n = [sum(m.size for m in difflib.SequenceMatcher(None, b, form(x), autojunk=False)
             .get_matching_blocks()) for x in (off, on)]
    return n[0] - n[1]


def _place(part: list, whole: list, near: int) -> int:
    """Where `part` lies in `whole`, the nearest `near`; -1 when it is not there whole."""
    n = len(part)
    at = [i for i in range(len(whole) - n + 1) if whole[i] == part[0] and whole[i:i + n] == part] \
        if n else []
    return min(at, key=lambda i: abs(i - near)) if at else -1


class _Prepared(Exception):
    """The texts are ready; the alignment is not needed."""


def texts_kept(co, i: int) -> dict:
    """`{siglum: {'base', 'window', 'off', 'on'}}` (lists of words) of unit `i`."""
    out, cur = {}, {}
    real = co._window_exception, co._overlong, co.abbreviate_after

    def seen(t, sheets, e, report):
        cur['t'] = t
        return real[0](t, sheets, e, report)

    def kept(base_txt, trimmed, siglum, report):
        if siglum in ('Ee', 'Ce'):
            d = out.setdefault(siglum, {'base': str(base_txt).split(), 'window': [str(w) for w in cur['t'].split()]})
            d[cur['way']] = [str(w) for w in trimmed.split()]

    def stop(*_):
        raise _Prepared
    sheets = {}
    txt = {e: t for e, t in co.texts(co._units(), i, {}, sheets=sheets).items() if e != 'ms'}
    co._window_exception, co._overlong, co.abbreviate_after = seen, kept, stop
    try:
        for way in WAYS:
            cur['way'] = way
            with switched(co, SWITCH, way == 'on'):
                try:
                    co.variantes(dict(txt), {}, sheets=sheets)
                except _Prepared:
                    pass
    finally:
        co._window_exception, co._overlong, co.abbreviate_after = real
    return out


def edges(uid: str) -> tuple:
    co = _collate()
    three = lambda ws: list(zip(ws, ws[1:], ws[2:]))
    rows = []
    try:
        got = texts_kept(co, co.locate(co._units(), uid))
        for e, d in got.items():
            b, w, off, on = d['base'], d['window'], d['off'], d['on']
            i = _place(off, w, 0)
            j = _place(on, w, i)
            row = dict(zip(COLUMNS, (uid, e, len(b), len(w), len(off), len(on),
                                     edge(b, off), edge(b, on), edge(b[::-1], off[::-1]),
                                     edge(b[::-1], on[::-1]))))
            if i >= 0 and j >= 0:
                head, tail = w[i:max(i, min(j, i + len(off)))], w[max(i, min(j + len(on), i + len(off))):i + len(off)]
                row.update({'out before': len(head), 'out after': len(tail),
                            'in before': max(0, i - j),
                            'in after': max(0, j + len(on) - i - len(off))})
                fb, fk = set(three([_fold(x) for x in b])), set(three([_fold(x) for x in on]))
                lost = [sum(1 for x in three([_fold(y) for y in part]) if x in fb and x not in fk)
                        for part in (head, tail)]
                row['own lost'] = sum(lost)
                row['pairs lost'] = pairs_lost(b, off, on) if off != on else 0
                if sum(lost) or (row['pairs lost'] or 0) >= 3 or min(x if x is not None else 0 for x in (row['start on'], row['end on'])) <= -4:
                    row['text'] = (f'…{" ".join(head[-25:])} ‖ {" ".join(on[:12])} … '
                                   f'{" ".join(on[-12:])} ‖ {" ".join(tail[:25])}…')
            rows.append(row)
    except Exception as x:                               # kept: an error is also a result
        return uid, rows, repr(x)
    return uid, rows, None


def claims(uid: str) -> tuple:
    co = _collate()
    off, on = (composed(co, uid, SWITCH, way == 'on', set()) for way in WAYS)
    if not (isinstance(off, set) and isinstance(on, set)):
        return uid, None, f'{off if isinstance(off, str) else on}'
    return uid, [dict(zip(CLAIM_COLUMNS, (uid, sign, *c)))
                 for sign, cs in (('-', off - on), ('+', on - off))
                 for c in sorted(cs, key=_claim_order)], None


def bucket(x) -> str:
    if x is None:
        return 'no run'
    if x == 0:
        return '0'
    return ('+' if x > 0 else '-') + ('1-3' if abs(x) <= 3 else '4-10' if abs(x) <= 10 else '>10')


def run(processes: int = None, only: list = None, which: str = 'nueva', notes: bool = True) -> dict:
    t0, co = time.time(), _collate()
    todo = list(only) if only else sample(co, which)
    tag = '' if which == 'nueva' else '_' + which
    with multiprocessing.get_context('fork').Pool(processes or min(3, os.cpu_count() or 1)) as pool:
        rows, errors = [], []
        for uid, got, error in pool.imap(edges, todo, chunksize=4):
            rows += got
            errors += [f'{uid}: {error}'] if error else []
        t1 = time.time()
        said = []
        for uid, got, error in pool.imap(claims, todo if notes else [], chunksize=2):
            errors += [f'{uid}: {error}'] if error else []
            said += got or []
    S = {'date': time.strftime('%Y-%m-%d %H:%M'), 'table sha256': table_sha256(), 'sample': which,
         'units': len(todo), 'errors': errors, 'editions': {}}
    for e in ('Ee', 'Ce'):
        rs = [r for r in rows if r['edition'] == e]
        S['editions'][e] = {'texts': len(rs),
                            'words out': sum((r.get('out before') or 0) + (r.get('out after') or 0) for r in rs),
                            'words in': sum((r.get('in before') or 0) + (r.get('in after') or 0) for r in rs),
                            'texts with own words lost': sum(1 for r in rs if r.get('own lost')),
                            'texts with 3 pairs lost or more': sum(1 for r in rs if (r.get('pairs lost') or 0) >= 3),
                            **{f'{side} {way}': {
                                'within 3': sum(1 for r in rs if r[f'{side} {way}'] is not None
                                                and abs(r[f'{side} {way}']) <= 3),
                                **dict(collections.Counter(bucket(r[f'{side} {way}']) for r in rs))}
                               for side in ('start', 'end') for way in WAYS}}
    S.update({'units with claims that change': len({c['unit'] for c in said}),
              'claims': {w: dict(collections.Counter(c['witness'].split('-')[0] for c in said
                                                     if c['change'] == w)) for w in '-+'},
              'seconds': [round(t1 - t0), round(time.time() - t1)]})
    _table(output(f'auto_bounds{tag}.tsv', only), COLUMNS, rows)
    if notes:
        _table(output(f'auto_bounds{tag}_claims.tsv', only), CLAIM_COLUMNS, said)
    with open(output(f'auto_bounds{tag}_summary.json', only), 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1)
    print(json.dumps(S, ensure_ascii=False, indent=1))
    return S


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--procesos', type=int)
    ap.add_argument('--muestra', choices=('nueva', 'bordes', 'todas'), default='nueva')
    ap.add_argument('--sin-notas', action='store_true')
    ap.add_argument('--unidades', nargs='+')
    a = ap.parse_args()
    run(a.procesos, a.unidades, a.muestra, not a.sin_notas)
