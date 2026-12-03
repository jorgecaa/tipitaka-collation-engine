"""Phase 2 of docs/planes/PLAN-ediciones-sin-decir.md: the third measurement, the external
contrast: what an independent alignment says of the claims the candidates would bring in.

    FOUREDITIONS_SALIDAS=<unfiltered generation> python -m foureditions.research.precision.measure_contrast

Of the Cᵉ claims at the door of the routes (`research/precision/routes.tsv`, which
`measure_routes.py` writes on the unfiltered XML), tipitaka.lk's links between the BJT and the
CST are asked two things. The links were placed by another program, with another tokenizer
(`research/precision/cst_links.py`): what is independent of our collation is the siting.

  sitio     is there a difference of theirs over our words, and does its CST (the VRI's)
            reading have our lemma's letters? —`same`; `partly`: one contains the other;
            `other reading`; `no difference there`: they find BJT = CST at our words—.
            `cst_links.contrast_claim` asks this, and keeps one difference: here all that
            overlap the claim are kept.
  lectura   is our reading among the BJT words of those differences? (`contrast_claim` does
            not ask: it compares the CST side with our lemma, not the BJT side with our
            reading.)

The claims are grouped by what the ways of taking the candidates do with them
(`measure_routes.WAYS`: a way brings the claim in, none does), and the same two questions are
asked of a sample of the published XML's Cᵉ claims, which all passed the routes: the line to
compare with. Of Eᵉ nothing is asked here: read at the word address the collation itself
wrote, the digital copy agrees with 98.7 % of the claims at the door that no way brings in
(`measure_routes --contraste`), so it tells nothing of their siting.

Writes `research/precision/contrast.tsv` and `contrast_summary.json`. Reads our XML and the
copy of the links (`var/cst-links/`); decides nothing and writes nothing of the edition.
**Named `measure_`** to stay outside the collation fingerprint.
"""
from __future__ import annotations

import argparse
import collections
import csv
import json
import os
import re
import sys

from foureditions.config.runtime import project_path, workspace_root
from foureditions.research.precision import copy_check, matching
from foureditions.research.precision import cst_links as cl
from foureditions.research.precision.measure_routes import ROUTES, WAYS

OUT_DIR = os.path.join(workspace_root(), 'research', 'precision')
OUT = os.path.join(OUT_DIR, 'contrast.tsv')
SUMMARY = os.path.join(OUT_DIR, 'contrast_summary.json')
COLUMNS = ['group', 'way', 'archivo', 'unit', 'nota', 'clase', 'lema', 'lectura', 'at', 'sitio',
           'lectura suya', 'their_bjt', 'their_cst', 'why']
SITES = ('same', 'partly', 'other reading', 'no difference there')
NONE = ('ninguna',)
#: of the published XML's Cᵉ claims, one in every `EVERY`
EVERY = 25


def their_differences(c: dict):
    """`(over, tokens, ei)` of a Cᵉ reading or addition: tipitaka.lk's differences
    (`(start, end, CST reading)` in their numbering of the entry `ei`) that overlap the words of
    our address; or `(None, why)` when they cannot be read. The first half of
    `cst_links.contrast_claim`, keeping every difference: that keeps the first."""
    m = cl._AT.match(c['direccion'].get('at', ''))
    if not m:
        return None, 'no address'
    ref, o1, o2 = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
    file, pnum = ref.rsplit(':', 1)
    if file not in cl.files():
        return None, 'file not linked'
    pi = cl.page_index(file).get(int(pnum))
    if pi is None:
        return None, 'page not in source'
    _, _, to_theirs, tokens = cl.page_map(file, pi)
    span = [to_theirs.get(o) for o in range(o1, o2 + 1)]
    if any(s is None for s in span):
        return None, 'address not paired'
    entries = {e for e, _ in span}
    if len(entries) != 1:
        return None, 'address across entries'
    ei = entries.pop()
    key = f'{pi}:{ei}'
    why = cl.usable(file, key)
    if why:
        return None, 'not usable'
    if not cl.links(file)[key]['c']:
        return None, 'no counterpart'
    if not cl._book_ok(file, key, c['archivo']):
        return None, 'other place'
    t1, t2 = min(t for _, t in span), max(t for _, t in span)
    over = [d for d in cl._their_diffs(file, key)
            if (d[0] < d[1] and d[0] <= t2 and d[1] > t1)
            or (d[0] == d[1] and t1 <= d[0] <= t2 + 1)]
    return (over, tokens, ei), ''


def judge(c: dict) -> dict:
    """`{'sitio': …, 'lectura suya': …}` of a Cᵉ claim against the links. The site is as
    `cst_links.contrast_claim` judges it (the code of the published contrast); what is added
    here is the reading: is it among the BJT words of every difference of theirs that overlaps
    the claim?"""
    r = cl.contrast_claim(c)
    out = {'sitio': r['verdict'], 'lectura suya': '', 'at': r['at'],
           'their_bjt': r.get('their_bjt', ''), 'their_cst': r.get('their_cst', ''), 'why': r['reason']}
    if r['verdict'] in ('same', 'partly', 'other reading'):
        category = copy_check.CATEGORY[c['clase']]
        reading = '' if category == matching.OMISSION else (copy_check.content(c, category)[0] or '')
        x, why = (None, '') if category == matching.OMISSION else their_differences(c)
        if x is not None:
            over, tokens, ei = x
            theirs = cl.same_letters(' '.join(' '.join(tokens[ei][d[0]:d[1]]) for d in over))
            out['their_bjt'] = ' '.join(' '.join(tokens[ei][d[0]:d[1]]) for d in over)
        ours = cl.same_letters(reading)
        out['lectura suya'] = ('' if not ours or x is None else
                               'our reading is in their BJT' if ours in theirs
                               else 'our reading is not in their BJT')
    return out


# ─────────────────────────────────────────────── the claims
def _key(c: dict) -> tuple:
    return (c['archivo'], c['unidad'], c['nota'], c['edicion'], c['clase'],
            str(c.get('lectura') or copy_check.content(c, copy_check.CATEGORY.get(c['clase']))[0]))


def at_the_door(tsv: str = None) -> list:
    """The Cᵉ rows of `routes.tsv` with evidence, and the ways that bring each one in."""
    with open(tsv or os.path.join(OUT_DIR, 'routes.tsv'), encoding='utf-8', newline='') as fh:
        rows = list(csv.DictReader(fh, delimiter='\t'))
    out = []
    for x in rows:
        if x['edition'] != 'Ce' or x['lleva'] == 'sin evidencia':
            continue
        if sum(x[k] == 'True' for k in ROUTES) >= 2:        # not at the door
            continue
        out.append((x, [w for w in WAYS if int(x.get(f'con {w}') or 0) >= 2]))
    return out


def claims_of(xml_dir: str, wanted: set) -> dict:
    """`{key: claim}` of the Cᵉ claims of the XML in `xml_dir` whose `(file, unit, note)` is
    among `wanted`."""
    from foureditions.apparatus import xml_notes
    saved, xml_notes.XML = xml_notes.XML, xml_dir
    copy_check._FILES.clear()
    try:
        out = {}
        for name in xml_notes.archivos():
            stem = name[:-len('.mul.xml')]
            if not any(w[0] == stem for w in wanted):
                continue
            for c in copy_check._file(stem)[1]:
                if c['edicion'] == 'Ce' and not c['aparato'] and (c['archivo'], c['unidad'], c['nota']) in wanted:
                    out[_key(c)] = c
        return out
    finally:
        xml_notes.XML = saved
        copy_check._FILES.clear()


def published_sample() -> list:
    """One in every `EVERY` Cᵉ claims of the published XML (all passed the routes)."""
    from foureditions.apparatus import xml_notes
    saved, xml_notes.XML = xml_notes.XML, project_path('tipitaka-collated')
    try:
        out, n = [], 0
        for name in xml_notes.archivos():
            stem = name[:-len('.mul.xml')]
            if not re.match(r's0[1-4]|s0509m|s0510m', stem):
                continue                    # the files whose BJT files are linked (`cst_links.claims`)
            for c in copy_check._file(stem)[1]:
                if c['edicion'] == 'Ce' and not c['aparato'] and c['clase'] in copy_check.CATEGORY:
                    n += 1
                    if n % EVERY == 0:
                        out.append(c)
        return out
    finally:
        xml_notes.XML = saved
        copy_check._FILES.clear()


# ─────────────────────────────────────────────── the tables
def _table(title: str, head: list, rows: list) -> None:
    print(f'\n{title}')
    print('  ' + '  '.join(f'{h:<{max(10, len(h)) if i else len(h)}}' for i, h in enumerate(head)))
    for r in rows:
        cells = []
        for i, c in enumerate(r):
            c = str(c)
            cells.append(c if not i else f'{c:>{max(10, len(str(head[i])))}}')
        print('  ' + '  '.join(cells))


def _pct(x: int, n: int) -> str:
    return f'{100 * x / n:.1f}' if n else ''


def groups(judged: list) -> dict:
    """`{group: tally}`: `judged` is `[(group, row)]`. Of each group: the claims, those whose
    site tipitaka.lk confirms (`same`), those where it finds a difference of another extent
    (`partly`), and among both, those whose reading is in the BJT words of it."""
    S = {}
    for g in sorted({g for g, _ in judged}, key=str):
        rs = [r for gg, r in judged if gg == g]
        d = collections.Counter(r['sitio'] for r in rs)
        there = [r for r in rs if r['sitio'] in ('same', 'partly', 'other reading')]
        reading = collections.Counter(r['lectura suya'] for r in there)
        S[str(g)] = {'claims': len(rs), 'difference there': len(there), **{s: d[s] for s in SITES},
                     'not checked': d['not checked'],
                     'our reading is in their BJT': reading['our reading is in their BJT'],
                     'our reading is not in their BJT': reading['our reading is not in their BJT']}
    return S


def report(door: list, base: list) -> dict:
    """Print the tables: by group of the door, and the published sample beside."""
    S = {'door': groups(door), 'published': groups(base)}
    head = ['group', 'claims', 'difference there', 'same', '%', 'partly', '%', 'other', 'none',
            'reading in BJT', '% of there']
    rows = []
    for g, d in S['door'].items():
        rows.append([g, d['claims'], d['difference there'], d['same'], _pct(d['same'], d['claims']),
                     d['partly'], _pct(d['partly'], d['claims']), d['other reading'],
                     d['no difference there'], d['our reading is in their BJT'],
                     _pct(d['our reading is in their BJT'], d['difference there'])])
    for g, d in S['published'].items():
        rows.append([g, d['claims'], d['difference there'], d['same'], _pct(d['same'], d['claims']),
                     d['partly'], _pct(d['partly'], d['claims']), d['other reading'],
                     d['no difference there'], d['our reading is in their BJT'],
                     _pct(d['our reading is in their BJT'], d['difference there'])])
    _table('Cᵉ claims against tipitaka.lk\'s links: is there a difference of theirs at our words '
           '(and is it our lemma), and is our reading among their BJT words', head, rows)
    return S


# ─────────────────────────────────────────────── the run
def run(xml_dir: str = None) -> dict:
    """Judge the Cᵉ claims at the door and the published sample; write `contrast.tsv` and
    `contrast_summary.json`; print the tables. `xml_dir`: the unfiltered generation's XML
    (default: the one `FOUREDITIONS_SALIDAS` names)."""
    from foureditions.apparatus import xml_notes
    xml_dir = xml_dir or xml_notes.XML
    door = at_the_door()
    claims = claims_of(xml_dir, {(x['archivo'], x['unit'], int(x['nota'])) for x, _ in door})
    rows, judged, missing = [], [], 0
    for x, ways in door:
        c = claims.get((x['archivo'], x['unit'], int(x['nota']), 'Ce', x['clase'], str(x['lectura'])))
        if c is None:
            missing += 1
            continue
        r = judge(c)
        for g in (ways or list(NONE)):
            judged.append((f'entra · {g}' if ways else g, r))
        rows.append({'group': ' · '.join(ways) if ways else 'ninguna', 'way': ' '.join(ways),
                     'archivo': x['archivo'], 'unit': x['unit'], 'nota': x['nota'], 'clase': x['clase'],
                     'lema': x['lema'], 'lectura': x['lectura'], **{k: r.get(k, '') for k in (
                         'at', 'sitio', 'lectura suya', 'their_bjt', 'their_cst', 'why')}})
    base = [('published (every %dth)' % EVERY, judge(c)) for c in published_sample()]
    S = report(judged, base)
    S.update(xml=xml_dir, claims_not_found_again=missing)
    os.makedirs(OUT_DIR, exist_ok=True)
    with open(OUT, 'w', encoding='utf-8', newline='') as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    with open(SUMMARY, 'w', encoding='utf-8') as fh:
        json.dump(S, fh, ensure_ascii=False, indent=1, default=str)
    print(f'\n{len(rows)} claims of the door judged ({missing} not found again) · {len(base)} of the '
          f'published XML · {OUT} · {SUMMARY}')
    return S


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--xml', help='the folder of the unfiltered XML (default: the one '
                                     'FOUREDITIONS_SALIDAS names)')
    a = parser.parse_args(argv)
    run(a.xml)
    return 0


if __name__ == '__main__':
    sys.exit(main())
