"""The figures of docs/PLAN-patthana.md («Lo medido»), made again from the sources and the published
XML, and how much text the engine leaves uncollated in the Paṭṭhāna (phase 0; 2026-12-24).

    python -m foureditions.research.precision.measure_patthana [--procesos 3]
    python -m foureditions.research.precision.measure_patthana --coste      (minutes: collates all)

Tables, each a job of its own: `published` (readings of each edition in the XML of the Paṭṭhāna,
reliable or not), `outside` (words of the VRI in no unit), `repetition` (words and groups of words
that occur once), `milestones` («…paccayena paccayo» and the counts, in order in each edition),
`pts` (pages, words and abbreviations of the PTS) and `uncollated` (what the engine's cut into
blocks leaves without an edition, and what it trims at the edges of its text).

`uncollated` stops the engine once the blocks are cut: the search for the extent of the
abbreviations, which comes before and does not touch the cut, is left out. Reads only; Eᵉ is not
collated here (docs/rules.md, §3): `pts` and its milestones count the printed text. Writes
`research/precision/patthana_linea_base.json`; `--coste`, which is not reproducible to the second,
`patthana_coste.json`. **Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import difflib
import json
import multiprocessing
import os
import re
import resource
import time

from foureditions.config.runtime import workspace_root
from foureditions.research.precision.measure_gate_divisions import _collate
from foureditions.research.precision.measure_pts_start import OUT_DIR

FILES = ('abh03m7', 'abh03m8', 'abh03m9', 'abh03m10', 'abh03m11')
XML = os.path.join(workspace_root(), 'build', 'collated', 'tipitaka-collated')
LARGE = ('Paṭṭh I.3', 'Paṭṭh II.1', 'Paṭṭh III.1', 'Paṭṭh IV.1', 'Paṭṭh V.1', 'Paṭṭh V.2')
VOLUMES = ('Tikap I', 'Tikap II', 'Tikap III', 'Dukap')
CONDITIONS = ('hetu', 'ārammaṇa', 'adhipati', 'anantara', 'samanantara', 'sahajāta', 'aññamañña',
              'nissaya', 'upanissaya', 'purejāta', 'pacchājāta', 'āsevana', 'kamma', 'vipāka',
              'āhāra', 'indriya', 'jhāna', 'magga', 'sampayutta', 'vippayutta', 'atthi', 'natthi',
              'vigata', 'avigata')


def units() -> list:
    """The units of the Paṭṭhāna with a VRI text, in the table's order."""
    return [u['id'] for u in _collate()._units() if u.get('book') == 'Paṭṭh' and u.get('cst')]


def _texts(uid: str, sheets: dict = None) -> dict:
    co = _collate()
    U = co._units()
    return co.texts(U, co.locate(U, uid), {}, sheets=sheets)


# ─────────────────────────────────────────────── the published XML
def published(f: str) -> dict:
    with open(os.path.join(XML, f + '.mul.xml'), encoding='utf-16') as fh:
        raw = fh.read()
    c = collections.Counter({'units': len(re.findall(r'<note type="collation-unit" status="collated"', raw)),
                             'notes': len(re.findall(r'<note type="collation" ', raw))})
    for m in re.finditer(r'<rdg\b[^>]*>', raw):
        c[re.search(r'wit="([^"]*)"', m[0])[1] + ('|unreliable' if 'unreliable="true"' in m[0]
                                                  else '|reliable')] += 1
    return dict(c)


# ─────────────────────────────────────────────── words of the VRI in no unit
def outside(_=None) -> dict:
    from foureditions.sources import vri
    co = _collate()
    U, inside = co._units(), collections.Counter()
    for uid in units():
        for p in co._vri_span(U, co.locate(U, uid)):
            inside[(p.file, id(p))] += 1
    out = {'in more than one unit, paragraphs': sum(n > 1 for n in inside.values())}
    for f in FILES:
        every = list(vri.paragraphs(f))
        left = [p for p in every if (f, id(p)) not in inside]
        pages = [(p.pages or {}).get('M') for p in left]
        out[f] = {'words': sum(len(p.text.split()) for p in every),
                  'outside': sum(len(p.text.split()) for p in left),
                  'pages M': [pages[0], pages[-1]] if left else []}
    for k in ('words', 'outside'):
        out[k] = sum(out[f][k] for f in FILES)
    return out


# ─────────────────────────────────────────────── repetition and milestones
def _fold(s: str) -> str:
    """Letters alone: no spaces, no signs, no length, no double letters, one nasal before a stop."""
    s = re.sub(r'[^a-zāīūṃñṅṇṭḍḷ]', '', s.lower().replace('ṁ', 'ṃ'))
    s = re.sub(r'(.)\1', r'\1', re.sub(r'[ñṅnm](?=[kgcjṭḍtdp])', 'ṃ', s))
    return s.translate(str.maketrans('āīūṇḷṭḍ', 'aiunltd'))


_ALT = '|'.join(sorted({_fold(c) for c in CONDITIONS}, key=lambda x: (-len(x), x)))
_ANSWER = re.compile(f'({_ALT})pacayenapacayo')
_COUNT = re.compile(f'((?:na|no|n)?(?:{_ALT})(?:pacaya|e|a|ya|iya|uya)?)(ekam|dve|tini|catari|panca|cha|'
                    'sata|atha|nava|dasa|ekadasa|dvadasa|terasa|cudasa|sataras|ekunavisa|ekavisa|'
                    'pavisa|sataisa)')


def milestones(text: str) -> list:
    f = _fold(text)
    found = [(m.start(), 'answer', m[1]) for m in _ANSWER.finditer(f)] \
        + [(m.start(), 'count', m[1][:14] + ' ' + m[2]) for m in _COUNT.finditer(f)]
    return [k[1:] for k in sorted(found)]


def in_order(a: list, b: list) -> int:
    return sum(x.size for x in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks())


def _pts_text(volumes: tuple) -> str:
    from foureditions.sources import gretil
    return ' '.join(p.texto.replace('-\n', '').replace('\n', ' ') for v in volumes
                    for _, p in sorted(gretil.paginas(v).items()))


def structure(uid: str) -> dict:
    txt = _texts(uid)
    words, base = txt['vri'].split(), milestones(txt['vri'])
    out = {'words': len(words), 'different words': len(set(words)), 'once, %': {}, 'milestones': len(base),
           'witness words': {}, 'in order': {}}
    for n in (1, 3, 5):
        groups = list(zip(*[words[i:] for i in range(n)]))
        c = collections.Counter(groups)
        out['once, %'][str(n)] = round(100 * sum(v == 1 for v in c.values()) / len(groups), 1)
    for e in ('se', 'ms', 'bjt', 'ke'):
        if e in txt:
            out['witness words'][e] = len(txt[e].split())
            out['in order'][e] = in_order(base, milestones(txt[e]))
    pts = {'Paṭṭh I.3': ('Tikap II', 'Tikap III'), 'Paṭṭh III.1': ('Dukap',)}.get(uid)
    if pts:
        out['in order']['pts, printed text'] = in_order(base, milestones(_pts_text(pts)))
    return out


# ─────────────────────────────────────────────── the PTS as printed
def pts(volume: str) -> dict:
    from foureditions.sources import gretil
    pages = gretil.paginas(volume)
    text = '\n'.join(p.texto for p in pages.values())
    return {'pages': len(pages), 'first': min(pages), 'last': max(pages), 'words': len(text.split()),
            'with º': len(re.findall(r'\S*[º°]\S*', text)),
            'cut with a point': len(re.findall(r'[^\W\d_]+\.\s+(?=[a-zāīūṃñṅṇṭḍḷ(])', text)),
            'initial and number': len(re.findall(r'\b[A-Z][a-z]{0,2}\s+\d+\b', text)),
            'ellipses': len(re.findall(r'\.\s\.\s\.|\.\.\.|…', text))}


# ─────────────────────────────────────────────── what the engine leaves uncollated
class _Cut(Exception):
    """The blocks are cut: nothing after them is wanted."""


def cut(txt: dict, sheets: dict = None) -> dict:
    """siglum → `[(base words of the block, words of the witness in it, words skipped)]`, as the
    engine cuts them (`collate._tables_apart`; the Mahāsaṅgīti, `collate.blocks`)."""
    from foureditions.alignment import colony, expansion
    co, got = _collate(), {}
    kept = (co._tables_apart, co.blocks, colony.swarm, expansion.spans_in_base)

    def take(tables):
        for ts, chunks in tables:
            for s in ts:
                got[s] = [(len(b.split()), len(segs[s].split()) if s in segs else 0,
                           segs[s].skipped if isinstance(segs.get(s), co._Uncollated) else 0)
                          for b, segs in chunks]
        raise _Cut

    def blocks(base, prepared, aparte=False):
        r = kept[1](base, prepared, aparte)
        return take([(tuple(prepared), r)]) if aparte else r
    co._tables_apart = lambda base, prepared: take(kept[0](base, prepared))
    co.blocks = blocks
    colony.swarm, expansion.spans_in_base = (lambda *a, **k: {}), (lambda *a, **k: [])
    try:
        for es, alone in (([e for e in txt if e != 'ms'], False), (['vri', 'ms'], True)):
            if len(es) > 1 and all(e in txt for e in es):
                try:
                    co.variantes({e: txt[e] for e in es}, {}, sheets, aparte=alone)
                except _Cut:
                    pass
    finally:
        co._tables_apart, co.blocks, colony.swarm, expansion.spans_in_base = kept
    return got


def uncollated(uid: str) -> dict:
    co, sheets = _collate(), {}
    txt = _texts(uid, sheets)
    out = {}
    got = cut(txt, sheets)
    for e, t in txt.items():
        if e == 'vri':
            continue
        blocks = got.get(co.SIGLUM[e])
        read = len(co._for_collation(t).split())
        if blocks is None:
            out[co.SIGLUM[e]] = {'not admitted': True, 'witness words': read}
            continue
        used = sum(w for _, w, _ in blocks)
        skipped = sum(k for *_, k in blocks)
        out[co.SIGLUM[e]] = {'base words': sum(b for b, *_ in blocks), 'blocks': len(blocks),
                             'largest block': max(b for b, *_ in blocks),
                             'base words without it': sum(b for b, w, _ in blocks if not w),
                             'witness words': read, 'witness words skipped': skipped,
                             'witness words trimmed or joined': read - used - skipped}
    return out


# ─────────────────────────────────────────────── the run
JOBS = {'published': published, 'outside': outside, 'structure': structure, 'pts': pts,
        'uncollated': uncollated}


def _job(job: tuple) -> tuple:
    kind, x = job
    return kind, x, JOBS[kind](x)


def cost(uid: str) -> tuple:
    from foureditions.rendering import tex
    co, sheets, report = _collate(), {}, {}
    txt = _texts(uid, sheets)
    t0 = time.time()
    vs = co.variantes(txt, report, sheets)
    tex.prune(list(vs), txt['vri'], txt)
    return uid, round(time.time() - t0, 1), resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024


def _pool(processes: int, fresh: bool = False):
    _collate()._units()                             # read once, before the fork
    return multiprocessing.get_context('fork').Pool(processes, maxtasksperchild=1 if fresh else None)


def run(processes: int) -> dict:
    t0, every = time.time(), units()
    order = sorted(every, key=lambda u: (u not in LARGE, every.index(u)))       # the long ones first
    jobs = [('structure', u) for u in LARGE] + [('uncollated', u) for u in order] + [('outside', None)] \
        + [('published', f) for f in FILES] + [('pts', v) for v in VOLUMES]
    got = collections.defaultdict(dict)
    with _pool(processes) as pool:
        for kind, x, r in pool.imap_unordered(_job, jobs, chunksize=1):
            got[kind][x] = r
    total = collections.Counter()
    for f in FILES:
        total.update(got['published'][f])
    left = collections.defaultdict(collections.Counter)
    for u in every:
        for s, r in got['uncollated'][u].items():
            left[s].update({k: v for k, v in r.items() if k not in ('largest block', 'blocks')})
            left[s]['units'] += 1
    summary = {
        'published': dict(sorted(total.items())), 'outside': got['outside'][None],
        'structure': {u: got['structure'][u] for u in LARGE},
        'pts': {v: got['pts'][v] for v in VOLUMES},
        'uncollated': {s: dict(sorted(c.items())) for s, c in sorted(left.items())},
        'uncollated by unit': {u: dict(sorted(got['uncollated'][u].items())) for u in every}}
    with open(os.path.join(OUT_DIR, 'patthana_linea_base.json'), 'w', encoding='utf-8') as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in summary.items() if k != 'uncollated by unit'},
                     ensure_ascii=False, indent=1))
    print(f'{time.time() - t0:.0f} s')
    return summary


def run_cost(processes: int) -> None:
    t0, rows, words = time.time(), {}, {u: len(_texts(u)['vri'].split()) for u in units()}
    with _pool(processes, fresh=True) as pool:      # a process per unit: its own memory peak
        for uid, seconds, mb in pool.imap_unordered(cost, sorted(words, key=words.get, reverse=True),
                                                    chunksize=1):
            rows[uid] = {'words': words[uid], 'seconds': seconds, 'peak MB': mb}
            print(uid, rows[uid], flush=True)
    out = {'processes': processes, 'seconds, all units': round(sum(r['seconds'] for r in rows.values())),
           'peak MB': max(r['peak MB'] for r in rows.values()), 'units': {u: rows[u] for u in words}}
    with open(os.path.join(OUT_DIR, 'patthana_coste.json'), 'w', encoding='utf-8') as fh:
        json.dump(out, fh, ensure_ascii=False, indent=1)
    print({k: v for k, v in out.items() if k != 'units'}, f'{time.time() - t0:.0f} s')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--procesos', type=int, default=min(3, os.cpu_count() or 1))
    ap.add_argument('--coste', action='store_true', help='time and memory of the real collation')
    a = ap.parse_args()
    run_cost(a.procesos) if a.coste else run(a.procesos)
