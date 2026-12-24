"""The bench of the Paṭṭhāna: fabricated changes on the VRI's own text, and what the engine finds of
them and makes up (docs/PLAN-patthana.md, phase 0; 2026-12-24).

    python -m foureditions.research.precision.measure_patthana_bench --fabricar      (once: frozen)
    python -m foureditions.research.precision.measure_patthana_bench --medir hoy [--procesos 3]

**Two parts, by units**: `abierto`, to work with, and `reservado`, which nothing opens before phase 5
(`--reservado`). The units are paired by length and each pair is drawn (`SEEN`: three were read while
this was written, and stay in the open part). Both are frozen in
`research/precision/patthana_banco_*.jsonl.gz`, base included, with their SHA-256 in
`patthana_banco.json`: a later change of the windows does not move them.

Every edition's text is the base with changes of its own, planted `RATES` times per 1,000 words
(**chosen, not measured on the editions**), three words apart at least:

    grafia       another spelling of the word (`ground_truth._respell`), none that is a convention
    termino      another term of the same class: condition, count, kusala/akusala
    omision      1–4 words missing; `omision_larga`, 8–20
    adicion      1–3 words more, taken from elsewhere in the unit
    movida       two neighbouring conditions exchanged: each formula in the other's slot
    trasladada   a whole clause taken from its slot and written after the next one
    pe           2–12 words replaced by `…pe…`
    cortada      Cᵉ and Eᵉ: a condition cut as Cᵉ prints it (`anantara…pe….`, `anantarapacca…pe….`),
                 with its `paccayo`; 5,981 times in II.1, III.1 and IV.1, and hardly ever in Sᵉ and Mᵉ
    grado, punto, inicial   Eᵉ only: `hetuº`, `hetup.`, `H 7`

Omissions and additions that could stand one word further and give the same text are not planted: the
place would not be determined. Eᵉ is written for phase 4 and **not measured here**: the engine leaves
it out of the Paṭṭhāna (docs/rules.md, §3). Kᵉ is fabricated in every unit, though the edition is read
in two only. Not fabricated: the text of the neighbouring units at the edges, the VRI's own marks,
word division and sandhi.

`--medir` collates in memory (`collate.variantes`, then `tex.prune`, as the XML does), before the
score and the verification that mark a reading as reliable. It says of each change whether a true
note tells it, and of each note whether the edition reads that there. Writes
`patthana_banco_<name>.json` and `_<name>.tsv.gz`. **Named `measure_`** to stay outside the
collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import gzip
import hashlib
import io
import json
import multiprocessing
import os
import random
import re
import time

from foureditions.research.precision.measure_gate_divisions import _collate
from foureditions.research.precision.measure_patthana import CONDITIONS, _pool, _texts, cut, units
from foureditions.research.precision.measure_pts_start import OUT_DIR

SEED = 20261224
PARTS = ('abierto', 'reservado')
#: units whose results were read while the bench was being written: never in the reserved part
SEEN = ('Paṭṭh V.2', 'Paṭṭh VI.5', 'Paṭṭh VI.11')
EDITIONS = {'Se': 'se', 'Ke': 'ke', 'Ce': 'bjt', 'Ms': 'ms'}       # those the engine collates here
RATES = {'grafia': 6, 'termino': 6, 'omision': 4, 'omision_larga': 1, 'adicion': 5, 'movida': 2,
         'trasladada': 1, 'pe': 4}
RATES_OF = {'Ce': {**RATES, 'cortada': 4},
            'Ee': {**RATES, 'cortada': 4, 'grado': 3, 'punto': 3, 'inicial': 3}}
APART = 3                       # words at least between two changes of one edition
WINDOW = 20                     # words between two changes judged together (`_same_text`)
NEAR = 60                       # words at most between the two slots of a moved formula
TOLD = ('grafia', 'termino', 'omision', 'omision_larga', 'adicion', 'movida', 'trasladada')
COUNTS = ('ekaṃ', 'dve', 'tīṇi', 'cattāri', 'pañca', 'cha', 'satta', 'aṭṭha', 'nava', 'dasa',
          'ekādasa', 'dvādasa', 'terasa')
_CONDITION = re.compile('^(na)?(' + '|'.join(sorted(CONDITIONS, key=lambda c: (-len(c), c)))
                        + ')(paccay(?:ā|ena|o))$')


def _path(name: str) -> str:
    return os.path.join(OUT_DIR, f'patthana_banco{name}')


# ─────────────────────────────────────────────── fabrication
def _term(word: str, rng):
    """Another term of the word's class, or None."""
    m = _CONDITION.match(word)
    if m:
        return (m[1] or '') + rng.choice([c for c in CONDITIONS if c != m[2]]) + m[3]
    if word in COUNTS:
        return rng.choice([c for c in COUNTS if c != word])
    if word.startswith('akusal'):
        return word[1:]
    return 'a' + word if word.startswith('kusal') else None


def _convention(new: str, word: str) -> bool:
    """Is the difference one the project does not print: the nasal before a consonant, `by`/`vy`, or
    any other of `collate.same_reading`? Its silence would be right."""
    def plain(w):
        return re.sub(r'[ṅñṇnmṃ](?=[kgcjṭḍtdpb])', 'ṃ', w).replace('vy', 'by')
    return plain(new) == plain(word) or _collate().same_reading(new, word)


def _slides(words: list, a: int, b: int) -> bool:
    """Would leaving out the words [a, b) one place away give the same text?"""
    return (a > 0 and words[a - 1] == words[b - 1]) or (b < len(words) and words[a] == words[b])


def _added(words: list, i: int, extra: list) -> bool:
    """May `extra` stand after word `i`, and there only?"""
    return extra[-1] != words[i] and (i + 1 >= len(words) or extra[0] != words[i + 1])


def changes(words: list, rates: dict, rng) -> list:
    """The changes of one edition: `{t, a, b, print, read, wait, g}`, the base words [a, b) printed as
    `print`; `read`, what a true note says of them; `wait`, `note` or `none` (an abbreviation: no
    reading, no omission); `g`, the pair of a moved formula."""
    from foureditions.verification import ground_truth as gt
    n, out = len(words), []
    busy = [False] * n
    slots = [i for i, w in enumerate(words) if _CONDITION.match(w)]
    answers = [i for i in slots if words[i].endswith('paccayena')] or slots
    after = dict(zip(slots, slots[1:]))

    def free(a, b):
        return a >= 1 and b < n and not any(busy[max(0, a - APART):b + APART])

    def put(t, a, b, printed, read, wait='note', g=None):
        for i in range(a, b):
            busy[i] = True
        out.append({'t': t, 'a': a, 'b': b, 'print': printed, 'read': read, 'wait': wait, 'g': g})

    def one(t) -> bool:
        i = rng.choice(answers) if slots and t == 'cortada' else \
            rng.choice(slots) if slots and t in ('movida', 'trasladada', 'grado', 'punto', 'inicial') \
            else rng.randrange(1, max(2, n - 1))
        w = words[i]
        if t in ('grafia', 'termino'):
            new = gt._respell(w, rng) if t == 'grafia' else _term(w, rng)
            if new and new != w and free(i, i + 1) and not (t == 'grafia' and _convention(new, w)):
                put(t, i, i + 1, new, new)
                return True
        elif t in ('omision', 'omision_larga', 'pe'):
            b = i + rng.randint(*{'omision': (1, 4), 'omision_larga': (8, 20), 'pe': (2, 12)}[t])
            if free(i, b) and (t == 'pe' or not _slides(words, i, b)):
                put(t, i, b, '…pe…' if t == 'pe' else '', '', 'none' if t == 'pe' else 'note')
                return True
        elif t == 'adicion':
            k = rng.randint(1, 3)
            o = rng.randrange(0, max(1, n - k))
            extra = words[o:o + k]
            if free(i, i + 1) and _added(words, i, extra) \
                    and not set(extra) & set(words[max(0, i - 3):i + 4]):
                put(t, i, i + 1, ' '.join([w, *extra]), ' '.join([w, *extra]))
                return True
        elif t == 'movida':
            j = after.get(i)
            if j is None or not APART < j - i <= NEAR or not (free(i, i + 1) and free(j, j + 1)):
                return False
            x, y = _CONDITION.match(w), _CONDITION.match(words[j])
            if x[2] == y[2]:
                return False
            for k, own, other in ((i, x, y), (j, y, x)):
                new = (other[1] or '') + other[2] + own[3]
                put(t, k, k + 1, new, new, g=i)
            return True
        elif t == 'trasladada':
            j = after.get(i)
            if j is None:
                return False
            tail = [k + 1 + (k + 1 < n and words[k + 1] == 'paccayo') for k in (i, j)]
            a, b, k = tail[0] - rng.randint(3, 8), tail[0], tail[1] - 1
            if a < 1 or not APART < k - b <= NEAR or k + 1 >= n or not (free(a, b) and free(k, k + 1)):
                return False
            clause = words[a:b]
            if _slides(words, a, b) or not _added(words, k, clause):
                return False
            put(t, a, b, '', '', g=i)
            put(t, k, k + 1, ' '.join([words[k], *clause]), ' '.join([words[k], *clause]), g=i)
            return True
        else:                               # an abbreviation cut inside the word
            m = _CONDITION.match(w)
            b = i + 1 + (words[i + 1:i + 2] == ['paccayo'])
            if not m or not free(i, b):
                return False
            stem = (m[1] or '') + m[2]
            printed = {'cortada': rng.choice((stem, stem + 'pacca')) + '…pe….', 'grado': stem + 'º',
                       'punto': stem + 'p.', 'inicial': f'{m[2][0].upper()} {rng.randint(1, 13)}'}[t]
            put(t, i, b, printed, '', 'none')
            return True
        return False
    for t, rate in rates.items():
        for _ in range(max(1, round(n * rate / 1000))):
            for _attempt in range(60):
                if one(t):
                    break
    return sorted(out, key=lambda c: c['a'])


def printed(words: list, cs: list) -> str:
    """The edition's text: the base with its changes."""
    out, at = [], 0
    for c in cs:
        out += words[at:c['a']] + ([c['print']] if c['print'] else [])
        at = c['b']
    return ' '.join(out + words[at:])


def fabricate(uid: str, base: str) -> dict:
    words = base.split()
    return {'unit': uid, 'base': base, 'changes': {
        s: changes(words, RATES_OF.get(s, RATES), random.Random(f'{SEED}|{uid}|{s}'))
        for s in (*EDITIONS, 'Ee')}}


def draw(lengths: dict) -> dict:
    """unit → part: paired by length, one of each pair to each part."""
    rng, order = random.Random(SEED), sorted(lengths, key=lambda u: (-lengths[u], u))
    out = {}
    for i in range(0, len(order), 2):
        pair = order[i:i + 2]
        rng.shuffle(pair)
        pair.sort(key=lambda u: u not in SEEN)
        out.update(zip(pair, PARTS))
    return out


def freeze() -> dict:
    if os.path.exists(_path('.json')):
        raise SystemExit(f'{_path(".json")} exists: the bench is frozen')
    co = _collate()
    base = {u: co._for_collation(_texts(u)['vri']) for u in units()}
    part = draw({u: len(b.split()) for u, b in base.items()})
    record = {'seed': SEED, 'changes per 1,000 words': {
        s: RATES_OF.get(s, RATES) for s in (*EDITIONS, 'Ee')}, 'parts': {}}
    for p in PARTS:
        books = [fabricate(u, base[u]) for u in base if part[u] == p]
        raw = ''.join(json.dumps(b, ensure_ascii=False, sort_keys=True) + '\n' for b in books).encode()
        with open(_path(f'_{p}.jsonl.gz'), 'wb') as fh, \
                gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0) as gz:
            gz.write(raw)
        record['parts'][p] = {
            'sha256': hashlib.sha256(raw).hexdigest(), 'words': sum(len(b['base'].split()) for b in books),
            'changes': sum(len(c) for b in books for c in b['changes'].values()),
            'units': {b['unit']: len(b['base'].split()) for b in books}}
    with open(_path('.json'), 'w', encoding='utf-8') as fh:
        json.dump(record, fh, ensure_ascii=False, indent=1)
    print(json.dumps(record, ensure_ascii=False, indent=1))
    return record


def books(part: str) -> list:
    """The frozen books of a part, checked against their SHA-256."""
    with gzip.open(_path(f'_{part}.jsonl.gz')) as fh:
        raw = fh.read()
    with open(_path('.json'), encoding='utf-8') as fh:
        assert hashlib.sha256(raw).hexdigest() == json.load(fh)['parts'][part]['sha256'], part
    return [json.loads(x) for x in raw.decode().splitlines()]


# ─────────────────────────────────────────────── the judge
def truth(words: list, cs: list, a: int, b: int):
    """What the edition has on the base words [a, b): `(text, abbreviated?, whole?)`; `whole` is False
    when a change goes over the edge."""
    out, at, short, whole = [], a, False, True
    for c in cs:
        if c['b'] <= a or c['a'] >= b:
            continue
        whole &= a <= c['a'] and c['b'] <= b
        out += words[at:c['a']] + c['read'].split()
        short |= c['wait'] == 'none'
        at = max(at, c['b'])
    return ' '.join(out + words[at:b]), short, whole


def _same_text(words: list, cs: list, notes: list, spans: list) -> list:
    """The stretches around `spans` where the edition's notes, all applied to the base, give exactly
    its text: the difference is told, divided or placed otherwise than it was planted."""
    out, windows = [], []
    for a, b in sorted(spans):
        if windows and a - windows[-1][1] <= WINDOW:
            windows[-1][1] = max(windows[-1][1], b)
        else:
            windows.append([a, b])
    for a, b in windows:
        every = [(c['a'], c['b']) for c in cs] + [(x, y) for x, y, *_ in notes]
        while True:                         # whole notes and whole changes
            lo = min([a] + [x for x, y in every if x < b and a < y])
            hi = max([b] + [y for x, y in every if x < b and a < y])
            if (lo, hi) == (a, b):
                break
            a, b = lo, hi
        text, at = [], a
        inside = sorted(n for n in notes if n[0] < b and a < n[1])
        for x, y, reading, silence in inside:
            if x < at or silence == 'abbr.':
                break
            text += words[at:x] + reading.split()
            at = y
        else:
            has, short, _ = truth(words, cs, a, b)
            if not short and ' '.join(text + words[at:b]) == has:
                out.append((a, b))
    return out


def judge(words: list, cs: list, notes: list, agree: set) -> tuple:
    """`(changes with their outcome, notes with their verdict)` of one edition. `notes`:
    `(a, b, reading, silence)`; `agree`: base positions (from 0) where it is said to read the base.

    Of a note: `cierta`; `equivalente` (with those beside it, it gives the edition's exact text, but
    divided or placed otherwise); `inventada` (the edition has the base there); `otra lectura` (it differs
    there, but does not read that); `abreviatura` (a reading or an omission drawn from one). Of a
    change to be told: `dicha`, `en parte` (an omission told of some of its words), `mal dicha`,
    `acuerdo falso`, `callada`, `en otro sitio` (told by notes that are `equivalente`) and, from
    `measure`, `sin cotejar` and `retirada por orden` (seen, and withdrawn as a change of order). Of an abbreviation: `respetada` or `mal dicha`."""
    judged, silent, true_at, false_at = [], set(), set(), set()
    for a, b, reading, silence in notes:
        has, short, whole = truth(words, cs, a, b)
        inside = [c for c in cs if c['a'] < b and a < c['b']]
        if silence == 'abbr.':
            verdict = 'cierta' if short else 'inventada' if not inside else 'otra lectura'
        elif short:
            verdict = 'abreviatura'
        elif not inside:
            verdict = 'inventada'
        elif whole:
            verdict = 'cierta' if reading == has else 'otra lectura'
        else:           # an omission cut by the edge of another edition's note
            verdict = 'cierta' if not reading and all(
                not c['read'] for c in inside) and not has else 'otra lectura'
        judged.append((a, b, reading or silence, verdict))
        (true_at if verdict == 'cierta' else false_at).update(range(a, b))
        if verdict == 'cierta' and silence == 'om.':
            silent.update(range(a, b))
    out = []
    for c in cs:
        at = range(c['a'], c['b'])
        if c['wait'] == 'none':
            o = 'mal dicha' if any(i in false_at for i in at) else 'respetada'
        elif c['read']:
            o = 'dicha' if any(i in true_at for i in at) else None
        else:
            told = sum(i in silent or i in true_at for i in at)
            o = 'dicha' if told == len(at) else 'en parte' if told else None
        if o is None:
            o = 'mal dicha' if any(i in false_at for i in at) else 'acuerdo falso' \
                if c['read'] and len(c['read'].split()) == 1 and all(i in agree for i in at) else 'callada'
        out.append((c, o))
    doubtful = [(a, b) for a, b, _, v in judged if v in ('inventada', 'otra lectura')] \
        + [(c['a'], c['b']) for c, o in out if o not in ('dicha', 'respetada')]
    same = _same_text(words, cs, notes, doubtful)

    def within(a, b):
        return any(x <= a and b <= y for x, y in same)
    out = [(c, 'en otro sitio' if o not in ('dicha', 'respetada') and within(c['a'], c['b']) else o)
           for c, o in out]
    judged = [(a, b, t, 'equivalente' if v in ('inventada', 'otra lectura') and within(a, b) else v)
              for a, b, t, v in judged]
    return out, judged


@contextlib.contextmanager
def _transpositions(co, found: dict):
    """Records in `found` (siglum → base positions, from 0) the readings the engine saw and withdrew
    as a change of order (`collate.transposed`)."""
    engine = co.transposed

    def watched(vs):
        moved = engine(vs)
        for s, runs in moved.items():
            for a, b in runs:
                for v in vs[a:b + 1]:
                    if s in v.readings:
                        found.setdefault(s, set()).update(
                            range(v.position - len(v.base.split()), v.position))
        return moved
    co.transposed = watched
    try:
        yield
    finally:
        co.transposed = engine


def measure(book: dict) -> dict:
    from foureditions.rendering import tex
    co, t0 = _collate(), time.time()
    words = book['base'].split()
    txt = {'vri': book['base'], **{e: printed(words, book['changes'][s]) for s, e in EDITIONS.items()}}
    blocks = cut(txt)
    report, agree, quiet, collated = {}, {}, {}, []
    moved: dict = {}
    with _transpositions(co, moved):
        vs = co.variantes(txt, report, None, agree=agree, quiet=quiet, collated=collated)
    vs = co._with_concord(vs, agree, quiet, collated, report)
    assert co._for_collation(txt['vri']).split() == words, book['unit']
    kept, _ = tex.prune(list(vs), txt['vri'], txt)
    rows, count = [], collections.Counter()
    for s in EDITIONS:
        apart, at = set(), 0
        for n, w, _ in blocks.get(s, [(len(words), 0, 0)]):
            if not w:
                apart.update(range(at, at + n))
            at += n
        notes = []
        for v in kept:
            if s in v.readings:
                b = v.position
                a = b - len(v.base.split())
                assert words[a:b] == v.base.split(), (book['unit'], v.position)
                notes.append((a, b, v.readings[s], '' if v.readings[s] else v.silent(s)))
        done, judged = judge(words, book['changes'][s], notes,
                             {p - 1 for p, ss in agree.items() if s in ss})
        for c, o in done:
            if o in ('callada', 'acuerdo falso') and c['a'] in apart:
                o = 'sin cotejar'
            elif o in ('callada', 'acuerdo falso') and set(range(c['a'], c['b'])) & moved.get(s, set()):
                o = 'retirada por orden'
            count[f'{s}|cambio|{c["t"]}|{o}'] += 1
            rows.append((book['unit'], s, 'cambio', c['t'], c['a'], c['b'], c['print'], o))
        for a, b, said, verdict in judged:
            count[f'{s}|nota|{verdict}'] += 1
            if verdict not in ('cierta', 'equivalente'):
                rows.append((book['unit'], s, 'nota', '', a, b, said, verdict))
        count[f'{s}|palabras'] += len(words)
        count[f'{s}|sin cotejar'] += len(apart)
    return {'unit': book['unit'], 'rows': rows, 'count': dict(count), 'seconds': time.time() - t0}


def summarise(count: dict, editions: tuple = tuple(EDITIONS)) -> dict:
    out = {}
    for s in editions:
        get = {tuple(k.split('|')[1:]): n for k, n in count.items() if k.startswith(s + '|')}
        by = {}
        for t in RATES_OF['Ee' if s == 'Ee' else 'Ce']:
            by[t] = {k[2]: n for k, n in sorted(get.items()) if k[:2] == ('cambio', t)}
        planted = sum(sum(by[t].values()) for t in TOLD)
        told = sum(by[t].get('dicha', 0) for t in TOLD)
        elsewhere = sum(by[t].get('en otro sitio', 0) for t in TOLD)
        notes = {k[1]: n for k, n in sorted(get.items()) if k[0] == 'nota'}
        total = sum(notes.values())
        out[s] = {'words': get.get(('palabras',), 0), 'words uncollated': get.get(('sin cotejar',), 0),
                  'to be told': planted, 'told': told, 'told, %': round(100 * told / planted, 2),
                  'told elsewhere': elsewhere,
                  'notes': total, 'notes by verdict': notes,
                  'false notes, %': round(100 * sum(
                      n for v, n in notes.items() if v not in ('cierta', 'equivalente')) / max(1, total), 2),
                  'changes': by}
    return out


def run(name: str, part: str, processes: int, only: list = None) -> dict:
    t0 = time.time()
    jobs = [b for b in books(part) if not only or b['unit'] in only]
    jobs.sort(key=lambda b: -len(b['base']))
    with _pool(processes) as pool:
        got = {}
        for r in pool.imap_unordered(measure, jobs, chunksize=1):
            got[r['unit']] = r
            print(f"{r['unit']}: {r['seconds']:.0f} s", flush=True)
    total = collections.Counter()
    for r in got.values():
        total.update(r['count'])
    raw = io.StringIO()
    raw.write('unit\tedition\tkind\ttype\tfrom\tto\ttext\toutcome\n')
    for u in sorted(got):
        for row in got[u]['rows']:
            raw.write('\t'.join(map(str, row)) + '\n')
    data = raw.getvalue().encode()
    summary = {'part': part, 'units': sorted(got), 'editions': summarise(total),
               'rows sha256': hashlib.sha256(data).hexdigest()}
    with open(_path(f'_{name}.tsv.gz'), 'wb') as fh, \
            gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0) as gz:
        gz.write(data)
    with open(_path(f'_{name}.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(f'{time.time() - t0:.0f} s')
    return summary


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--fabricar', action='store_true')
    ap.add_argument('--medir', metavar='NAME')
    ap.add_argument('--reservado', action='store_true', help='phase 5 only')
    ap.add_argument('--unidades', nargs='*')
    ap.add_argument('--procesos', type=int, default=min(3, multiprocessing.cpu_count()))
    a = ap.parse_args()
    if a.fabricar:
        freeze()
    elif a.medir:
        run(a.medir, PARTS[a.reservado], a.procesos, a.unidades)
    else:
        ap.error('--fabricar or --medir NAME')
