"""Recall of the published XML's Cᵉ claims against tipitaka.lk's BJT ↔ CST differences.

Step 3 of making the three coverage measures converge (Jorge, 2026-11-28).  The reverse of
`cst_links.contrast_claim`: there, each of our Cᵉ claims was looked for among their
differences (precision); here, each of their differences is looked for among our published Cᵉ
claims (recall).  Used of their links what `cst_links` uses and nothing else (`src: rule`, no
`x`, text hash equal to our copy, CST book = the XML file; their word ranges and CST
readings; their `kind` only to leave out what the project declares identical or excludes).

A difference `[t1, t2, CST reading, kind]` of a body entry is, from Cᵉ's side:
  reading   BJT words and CST words        (t1 < t2, CST reading not empty)
  addition  BJT words, CST none            (t1 < t2, empty)        — our «Cᵉ inserts»
  omission  no BJT words, CST words        (t1 == t2)              — our «Cᵉ omits»

Left out, as not readings the XML carries by its rules: kinds `word-division`, `niggahita`,
`spelling-vy/by`, `peyyala` (abbreviation: one `inserts …pe…` at the mark); pairs whose letters
are equal by `cst_links.same_letters` or `collate.canonical_sandhi`, or identical by
`collate.same_reading`; one-word pairs the XML sets aside as spelling
(`measure_coverage_bound.spelling_by_rule`).  Only BJT pages of collated units (unit notes with
`status="collated"`, from each unit's `Ce` start page to the next unit's; a page shared with a
quarantined unit is left out).

Covered: a published Cᵉ claim whose word address (`at`) overlaps the difference's words on the
same page (readings, additions); for an omission, a published «Cᵉ omits» on the same BJT page
(`Ce-facs`) whose lemma letters share the CST reading's.

    python -m foureditions.research.precision.measure_cst_recall
"""
from __future__ import annotations

import collections
import glob
import json
import os
import random
import re
import sys

from foureditions.config.runtime import workspace_root

ROOT = workspace_root()
XML = os.path.join(ROOT, 'outputs', 'tipitaka-collated')
OUT = os.path.join(ROOT, 'research', 'precision', 'cst_recall.json')
SKIP_KINDS = {'word-division', 'niggahita', 'spelling-vy/by', 'peyyala'}
_AT = re.compile(r'^(.+?:\d+)#(\d+)(?:-(\d+))?$')
_FACS = re.compile(r'Ce-facs="bjt:([^":]+):(\d+)"')
_UNIT = re.compile(r'<note type="collation-unit"[^>]*?status="(\w+)"[^>]*?unit="([^"]+)"[^>]*?'
                   r'Ce="([^":]+):(\d+)"')


def collated_pages() -> dict:
    """`{bjt file: set of pages wholly inside collated units}`."""
    starts = collections.defaultdict(list)     # file -> [(page, status)]
    for f in sorted(glob.glob(os.path.join(XML, '*.mul.xml'))):
        raw = open(f, 'rb').read().decode('utf-16')
        for m in _UNIT.finditer(raw):
            starts[m.group(3)].append((int(m.group(4)), m.group(1)))
    out = {}
    for file, lst in starts.items():
        lst.sort()
        bad = set()
        for k, (p, st) in enumerate(lst):
            nxt = lst[k + 1][0] if k + 1 < len(lst) else p + 2
            rng = set(range(p, max(nxt, p + 1) + 1))
            if st != 'collated':
                bad |= rng
        good = set()
        for k, (p, st) in enumerate(lst):
            nxt = lst[k + 1][0] if k + 1 < len(lst) else p
            if st == 'collated':
                good |= set(range(p, nxt + 1))
        out[file] = good - bad
    return out


def our_claims():
    from foureditions.apparatus import xml_notes as xn
    from foureditions.research.precision import copy_check
    by_page, omissions = collections.defaultdict(list), collections.defaultdict(list)
    for c in xn.population():
        if c['edicion'] != 'Ce':
            continue
        if c['clase'] == 'omisión':
            raw = copy_check._file(c['archivo'])[0][c['_ini']:c['_fin']]
            m = _FACS.search(raw)
            lemma = copy_check.site(c)[0]
            if m and lemma:
                omissions[(m.group(1), int(m.group(2)))].append(lemma)
            continue
        m = _AT.match((c.get('direccion') or {}).get('at', ''))
        if m:
            by_page[m.group(1)].append((int(m.group(2)), int(m.group(3) or m.group(2))))
    return by_page, omissions


def main():
    from foureditions.alignment import collate as co
    from foureditions.research.precision import cst_links as cl
    from foureditions.research.precision import measure_coverage_bound as cb
    from foureditions.sources import bjt
    pages = collated_pages()
    by_page, omissions = our_claims()
    rows = []
    why = collections.Counter()
    for file in cl.files():
        ok_pages = pages.get(file, set())
        for key, r in cl.links(file).items():
            if cl.usable(file, key):
                why['link not usable'] += 1
                continue
            if not r['c'] or not all(b[0].endswith('.mul') for b in r['c']):
                why['no CST span'] += 1
                continue
            pi, ei = map(int, key.split(':'))
            pg = cl.source(file)['pages'][pi]
            if pg['pageNum'] not in ok_pages:
                why['page outside collated units'] += 1
                continue
            if pg['pali']['entries'][ei].get('type') not in bjt.BODY:
                why['not a body entry'] += 1
                continue
            ref, to_ours, _, tokens = cl.page_map(file, pi)
            for t1, t2, cst, kind in r['d']:
                if kind in SKIP_KINDS:
                    why[f'kind {kind}'] += 1
                    continue
                bjt_txt = ' '.join(tokens[ei][t1:t2])
                cst_txt = cl.roman(cst)
                if cl.same_letters(bjt_txt) == cl.same_letters(cst_txt) or \
                        (bjt_txt and cst_txt and (co.canonical_sandhi(bjt_txt.lower()) == co.canonical_sandhi(cst_txt.lower())
                                                  or co.same_reading(bjt_txt.lower(), cst_txt.lower(), 'Ce'))):
                    why['identical or sandhi'] += 1
                    continue
                if t2 - t1 == 1 and len(cst_txt.split()) == 1 and \
                        cb.spelling_by_rule(cst_txt.lower(), bjt_txt.lower(), False):
                    why['spelling by rule'] += 1
                    continue
                cat = 'omission' if t1 == t2 else ('addition' if not cst_txt.strip() else 'reading')
                if cat == 'omission':
                    want = cl.same_letters(cst_txt)
                    hit = any(want and (cl.same_letters(l) in want or want in cl.same_letters(l))
                              for l in omissions.get((file, pg['pageNum']), []))
                else:
                    ords = [to_ours.get((ei, t)) for t in range(t1, t2)]
                    ords = [o for o in ords if o]
                    if not ords:
                        why['words not paired with our sheet'] += 1
                        continue
                    o1, o2 = min(ords), max(ords)
                    hit = any(a <= o2 and b >= o1 for a, b in by_page.get(ref, []))
                rows.append({'file': file, 'page': pg['pageNum'], 'key': key, 'kind': kind,
                             'category': cat, 'bjt': bjt_txt, 'cst': cst_txt, 'covered': hit})
    def share(rs):
        return sum(r['covered'] for r in rs) / len(rs) if rs else None
    rnd = random.Random(20261128)
    by_page_rows = collections.defaultdict(list)
    for r in rows:
        by_page_rows[(r['file'], r['page'])].append(r)
    keys = list(by_page_rows)
    bs = sorted(share([r for k in (rnd.choice(keys) for _ in keys) for r in by_page_rows[k]])
                for _ in range(2000))
    res = {'differences': len(rows), 'recall': share(rows), 'recall_95_by_page': [bs[49], bs[1949]],
           'left_out': dict(why.most_common()),
           'by_category': {c: {'n': len(x), 'recall': share(x)} for c in ('reading', 'addition', 'omission')
                           for x in [[r for r in rows if r['category'] == c]]},
           'by_kind': {k: {'n': len(x), 'recall': share(x)}
                       for k in sorted({r['kind'] for r in rows})
                       for x in [[r for r in rows if r['kind'] == k]]},
           'by_book': {b: {'n': len(x), 'recall': share(x)}
                       for b in sorted({r['file'].split('-')[0] for r in rows})
                       for x in [[r for r in rows if r['file'].split('-')[0] == b]]}}
    json.dump(res | {'rows': rows}, open(OUT, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
