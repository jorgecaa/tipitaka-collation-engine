"""The declarations of repetition Cᵉ (BJT) prints in words —«(yathā … vitthāretabbaṃ)», «(…
peyyālo)»—, form by form, for the decision D2 of docs/PLAN-peyyalas-ce.md: which of them stand
for text the edition leaves out. **It gives no verdict**: the column `abbreviates` is left empty.

Read as the engine reads it (`pn.normalize`), canonical books only. `printed`: in brackets, or
without them (then the form is the sentence the word is in). `in VRI`: how many times the VRI
prints the same words, brackets or not: a declaration both editions print is common text.
`seen`: how many of its cases `peyyala.marks` already takes for a mark.

    python -m foureditions.research.precision.measure_peyyala_declarations

Writes `research/precision/peyyala_ce_declarations.tsv`. **Named `measure_`** to stay outside the
collation fingerprint.
"""
from __future__ import annotations

import collections
import multiprocessing
import os
import re

from foureditions.alignment import pali_norm as pn
from foureditions.alignment import peyyala
from foureditions.research.precision.measure_gate_divisions import _collate, _table
from foureditions.research.precision.measure_pts_start import OUT_DIR
from foureditions.sources import bjt

WORD = r'(?:peyyāl|vitthār|gaṇitabb|gaṇetabb|saṅkhitt)'
BRACKETS = re.compile(r'\([^()]{0,200}?' + WORD + r'[^()]{0,200}?\)', re.I)
#: Without brackets, only the words that give an instruction: «vitthārena» or «saṅkhittena» are
#: common words of the text.
BARE = re.compile(r'[^.…()?!:]*(?:vitthāretabb|vitthāro kātabb|vitthāro evaṃ|gaṇitabb|gaṇetabb|peyyāl)'
                  r'[^.…()?!:]*', re.I)
COLUMNS = ['no', 'printed', 'group', 'ending', 'form', 'cases', 'in titles', 'seen', 'in VRI', 'books',
           'first at', 'before', 'after', 'abbreviates']
AROUND = 70


#: The word that makes it a declaration, the first of these the form has.
GROUPS = (('vitthāretabba', 'vitthār'), ('gaṇetabba', 'gaṇ[ie]tabb'), ('peyyāla', 'peyyāl'),
          ('saṅkhitta', 'saṅkhitt'))


def _key(text: str) -> str:
    return ' '.join(re.sub(r'[^\w\s]+', ' ', text.lower()).split())


def _book(name: str) -> list:
    out = []
    for n, p in sorted(bjt._pages(name).items()):
        for e in p.entries:
            t = ' '.join(bjt.clean(pn.normalize(e.text, 'bjt', fold_case=False, libro=name)).split())
            marks = [(m.start, m.fin) for m in peyyala.marks(t, 'bjt', name)]
            inside = [m.span() for m in BRACKETS.finditer(t)]
            bare = [m.span() for m in BARE.finditer(t)
                    if not any(a < m.end() and m.start() < z for a, z in inside)]
            for how, spans in (('brackets', inside), ('no brackets', bare)):
                for a, z in spans:
                    out.append((how, _key(t[a:z]), name, n, e.is_title,
                                any(x < z and a < y for x, y in marks),
                                t[max(0, a - AROUND):a].strip(), t[z:z + AROUND].strip()))
    return out


def run() -> list:
    names = [n for n in bjt._names() if not n.startswith(('atta', 'anya'))]
    with multiprocessing.get_context('fork').Pool(min(4, os.cpu_count() or 1)) as pool:
        found = [x for part in pool.map(_book, names, chunksize=1) for x in part]
    co = _collate()
    U = co._units()
    vri = ' ' + _key(' '.join(filter(None, (co.complete_vri_text(U, i) for i in range(len(U)))))) + ' '
    forms = collections.defaultdict(list)
    for x in found:
        forms[x[:2]].append(x)
    rows = []
    for (how, form), xs in forms.items():
        last = form.split()
        rows.append({
            'printed': how, 'group': next(g for g, w in GROUPS if re.search(w, form)), 'ending': ' '.join(last[-2:] if len(last) > 1 and last[-1].startswith('kāt')
                                               else last[-1:]),
            'form': form, 'cases': len(xs), 'in titles': sum(x[4] for x in xs),
            'seen': sum(x[5] for x in xs), 'in VRI': vri.count(f' {form} '),
            'books': ' '.join(f'{b}:{k}' for b, k in
                              collections.Counter(x[2] for x in xs).most_common(4)),
            'first at': f'{xs[0][2]}:{xs[0][3]}', 'before': xs[0][6], 'after': xs[0][7],
            'abbreviates': ''})
    size = collections.Counter()
    for r in rows:
        size[r['printed'], r['group']] += r['cases']
    rows.sort(key=lambda r: (r['printed'], -size[r['printed'], r['group']], r['group'],
                             -r['cases'], r['form']))
    for n, r in enumerate(rows, 1):
        r['no'] = n
    _table(os.path.join(OUT_DIR, 'peyyala_ce_declarations.tsv'), COLUMNS, rows)
    return rows


if __name__ == '__main__':
    rows = run()
    for how in ('brackets', 'no brackets'):
        for g, _ in GROUPS:
            mine = [r for r in rows if (r['printed'], r['group']) == (how, g)]
            print(f"{how:12} {g:14} forms {len(mine):4}  cases {sum(r['cases'] for r in mine):5}  "
                  f"in titles {sum(r['in titles'] for r in mine):3}  seen {sum(r['seen'] for r in mine):3}  "
                  f"forms the VRI prints too {sum(r['in VRI'] > 0 for r in mine):3}")
