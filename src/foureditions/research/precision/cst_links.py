"""Contrast of the XML's Cᵉ claims with tipitaka.lk's BJT ↔ CST links.

Jorge, 2026-11-13: «haz los tres pasos, solo con src: rule».  The links
(github.com/pathnirvana/tipitaka.lk, `dev/cst-links`, format `bjt-cst/1`,
README there) align each Pāḷi entry of the BJT with its span in the VRI
(CST) and list where the two differ.  They were made by another program
(`cst_links.py` of tipitaka.lk), with another tokenizer, from the same two
texts: what is independent of our collation is the *siting*, not the
source.  Only links placed by that program are used (`src: rule`); those a
model checked (`opus-5.5`, `sonnet-5.5`) and those found through a parallel
or by content (`x`) are counted apart and not used.

Step 1 — the copy.  `var/cst-links/` (not versioned; `ORIGEN.txt` has the
commit): `python3 -m foureditions.research.precision.cst_links --descarga`.

Step 2 — the coordinates.  Their entry key is `<page_idx>:<entry_idx>` of
the BJT source file (`data/raw/bjt-fuente/…/text/<file>.json`) and their
word numbers are tokenizer v1 indices of that entry (`shared/tokenize.ts`,
reproduced in `v1`).  Our address is `file:page#ordinal` over the page's
normalised words (`raw_map.sheet`).  Per page, each v1 token of a body
entry is converted to roman (`pali_script.to_roman`), normalised as the
BJT module normalises, and paired with our sheet words by
`sequences.blocks` (as `raw_map` pairs raw tokens).  `--coordenadas`
measures it: coverage, entries whose text hash (`ph`) no longer matches our
copy, and a known truth — a difference of kind `word-division` must have
the same letters on both sides at its own word numbers and not one word
over.  Their CST paragraph numbers (`para.idx` of tipitaka.app's
`db/text.db`, not public) are the VRI XML's `<p>`, `<head>` and `<trailer>`
elements counted in order from 0: exact on DN 1, MN 1 and AN 4 (58 of 60,
59 of 61, 153 of 153 identical links), drifting in the Saṃyutta (cause not
found).  So nothing here decides with the CST side but its book and its
reading.

Step 3 — the contrast.  Per Cᵉ claim (reading, addition, omission) of the
files they link: is there a difference of theirs at our address, and does
their CST reading have our lemma's letters (`matching.letters`)?  An
omission has no address: it is looked for on the BJT page its `Ce-facs`
names, among their differences where CST has words the BJT lacks.

What is used of that project, and nothing else (Jorge, 2026-11-13: «usemos
solo lo que sirva de ese proyecto. lo demás, no se usa»): of each link
placed by its program (`src: rule`, no `x`, text hash `ph` equal to our
copy), the entry it links, its differences' word ranges and CST readings,
and the CST book.  Not used: links a model placed or checked, links through
a parallel or by content (`x`), the share `m`, the kinds of difference (save `word-division`, as the
known truth of step 2),
their CST paragraph and word numbers, the README's account of structural
differences, and their proofreading pipeline.

Nothing here writes outside `research/precision/` and `var/cst-links/`;
nothing reaches the XML.
"""
from __future__ import annotations

import collections
import csv
import functools
import hashlib
import json
import os
import re
import subprocess
import sys

from foureditions.alignment import pali_norm as pn, sequences
from foureditions.research.precision import copy_check, matching
from foureditions.sources import bjt, pali_script, raw_map

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
LINKS = os.path.join(ROOT, 'var', 'cst-links')
SOURCE = os.path.join(ROOT, 'data', 'raw', 'bjt-fuente', 'public', 'static', 'text')
OUT = os.path.join(ROOT, 'research', 'precision')
REPO = 'pathnirvana/tipitaka.lk'

# tokenizer v1 of tipitaka.lk (`shared/tokenize.ts`), byte for byte
_WORD = re.compile('\\{[^}\\n]+\\}|[඀-෿‍]+(?:(?:\\*\\*|__)[඀-෿‍]+)*|\\d+')


def v1(raw: str) -> list:
    out = []
    for m in _WORD.finditer(raw or ''):
        w = m.group(0)
        if w.startswith('{') or not w.replace('‍', ''):
            continue
        out.append(re.sub('‍|\\*\\*|__', '', w))
    return out


def download() -> None:
    """Step 1: every file of `dev/cst-links` into `var/cst-links/`."""
    os.makedirs(LINKS, exist_ok=True)
    api = f'https://api.github.com/repos/{REPO}/contents/dev/cst-links'
    listing = json.loads(subprocess.run(['curl', '-sL', api], capture_output=True, check=True).stdout)
    for x in listing:
        subprocess.run(['curl', '-sL', '-o', os.path.join(LINKS, x['name']), x['download_url']], check=True)
    head = json.loads(subprocess.run(['curl', '-sL', f'https://api.github.com/repos/{REPO}/commits?'
                                      'path=dev/cst-links&per_page=1'],
                                     capture_output=True, check=True).stdout)[0]
    with open(os.path.join(LINKS, 'ORIGEN.txt'), 'w') as fh:
        fh.write(f"{head['sha']} {head['commit']['committer']['date']}\n")


# ─────────────────────────────────────────────── step 2: the coordinates
def files() -> list:
    return sorted(n[:-5] for n in os.listdir(LINKS) if n.endswith('.json'))


@functools.lru_cache(maxsize=None)
def links(file: str) -> dict:
    with open(os.path.join(LINKS, file + '.json')) as fh:
        return json.load(fh)['paras']


@functools.lru_cache(maxsize=None)
def source(file: str) -> dict:
    with open(os.path.join(SOURCE, file + '.json')) as fh:
        return json.load(fh)


def _norm(token: str) -> list:
    """Our normalised words for one v1 token (none for a digit run)."""
    return pn.normalize(pali_script.to_roman(token), 'bjt').lower().split()


@functools.lru_cache(maxsize=None)
def page_map(file: str, page_idx: int):
    """`(ref, to_ours, to_theirs, tokens)` of one source page.

    `to_ours[(entry, tok)] = ordinal` (1-based, our sheet) and its inverse;
    `tokens[entry]` are the entry's v1 tokens in roman.  Only body entries
    are paired: our sheet has no headings."""
    pg = source(file)['pages'][page_idx]
    ref = f"{file}:{pg['pageNum']}"
    got = raw_map.sheet('Ce', ref)
    # paired by letters (`matching.letters`): our sheet words keep their
    # glued punctuation (`gotamo.`), the per-token words do not
    words = [matching.letters(w) or '\0' for w in got[0]] if got else []
    seq, keys, tokens = [], [], {}
    for ei, e in enumerate(pg['pali']['entries']):
        toks = v1(e.get('text', ''))
        tokens[ei] = [pali_script.to_roman(t, capitalize=False) for t in toks]
        if e.get('type') not in bjt.BODY:
            continue
        for ti, t in enumerate(toks):
            for w in _norm(t):
                if matching.letters(w):
                    seq.append(matching.letters(w))
                    keys.append((ei, ti))
    to_ours, to_theirs = {}, {}
    for i, j, n in sequences.blocks(seq, words):
        for k in range(n):
            to_ours.setdefault(keys[i + k], j + k + 1)
            to_theirs[j + k + 1] = keys[i + k]
    return ref, to_ours, to_theirs, tokens


@functools.lru_cache(maxsize=None)
def page_index(file: str) -> dict:
    return {pg['pageNum']: k for k, pg in enumerate(source(file)['pages'])}


def stale(file: str, key: str) -> bool:
    pi, ei = map(int, key.split(':'))
    text = source(file)['pages'][pi]['pali']['entries'][ei]['text']
    return hashlib.sha1(text.encode()).hexdigest()[:12] != links(file)[key]['ph']


def usable(file: str, key: str) -> str:
    """'' if the link may be used, else why not."""
    r = links(file).get(key)
    if r is None:
        return 'no link'
    if r.get('src') != 'rule':
        return 'src ' + str(r.get('src'))
    if 'x' in r:
        return f"x {r['x']}"
    if stale(file, key):
        return 'stale text'
    return ''


def roman(sinhala: str) -> str:
    return pali_script.to_roman(sinhala, capitalize=False)


_HOMORGANIC = re.compile(r'[ṅñṇnm](?=[kgcjṭḍtdpb])')


def same_letters(text: str) -> str:
    """`matching.letters`, with a nasal before a stop written `ṃ`.

    Their CST readings are stored in Sinhala script, which writes `ṅk` and
    `ṃk` alike (ං); converted back to roman both come out `ṃk`, so on that
    point the comparison cannot tell them apart (measured: 123 readings
    that differed only there, `anabhāvaṃkato` / `anabhāvaṅkato`).  Applied
    to both sides."""
    return _HOMORGANIC.sub('ṃ', matching.letters(text))


def coordinates() -> dict:
    """Step 2's measures, over every linked file."""
    out = collections.Counter()
    for f in files():
        if not os.path.exists(os.path.join(SOURCE, f + '.json')):
            out['file without source'] += 1
            continue
        for key, r in links(f).items():
            pi, ei = map(int, key.split(':'))
            out['links'] += 1
            out['src ' + str(r.get('src'))] += 1
            if 'x' in r:
                out[f"x {r['x']}"] += 1
            if stale(f, key):
                out['stale text'] += 1
                continue
            _, to_ours, _, tokens = page_map(f, pi)
            body = source(f)['pages'][pi]['pali']['entries'][ei].get('type') in bjt.BODY
            if body:
                for ti, t in enumerate(tokens[ei]):
                    if any(matching.letters(w) for w in _norm(t)):
                        out['body words'] += 1
                        out['body words paired'] += (ei, ti) in to_ours
            if r.get('src') != 'rule' or 'x' in r:
                continue
            for a, b, cst, kind in r['d']:
                if kind != 'word-division' or a >= b:
                    continue
                c = matching.letters(roman(cst))
                for shift in (0, -1, 1):
                    lo, hi = a + shift, b + shift
                    if lo < 0 or hi > len(tokens[ei]):
                        continue
                    out[f'word-division shift {shift:+d}'] += 1
                    out[f'word-division shift {shift:+d} equal'] += (
                        matching.letters(' '.join(tokens[ei][lo:hi])) == c)
    return dict(out)


# ─────────────────────────────────────────────── step 3: the contrast
_AT = re.compile(r'^(.+?)#(\d+)(?:-(\d+))?$')
_FACS = re.compile(r'Ce-facs="bjt:([^:"]+):(\d+)"')
COLUMNS = ['unit', 'note', 'class', 'concordance', 'verdict', 'reason', 'lemma', 'reading', 'at',
           'their_key', 'their_bjt', 'their_cst', 'their_book', 'xml_file']


def _their_diffs(file, key):
    return links(file)[key]['d']


def _book_ok(file, key, xml_file):
    c = links(file)[key]['c']
    return bool(c) and all(b[0] == xml_file + '.mul' for b in c)


def contrast_claim(c) -> dict:
    """One Cᵉ claim against the links."""
    cls = c['clase']
    category = copy_check.CATEGORY.get(cls)
    lemma, _, _ = copy_check.site(c)
    reading, _ = copy_check.content(c, category) if category else (None, '')
    note = copy_check._file(c['archivo'])[0][c['_ini']:c['_fin']]
    m3 = re.search(r'agree3="([^"]*)"', note)
    concordance = ('triple' if m3 and 'Ce' in m3.group(1).split() else 'double')
    row = {'unit': c['unidad'], 'note': c['nota'], 'class': cls, 'concordance': concordance,
           'lemma': lemma,
           'reading': reading or '', 'at': c['direccion'].get('at', ''), 'xml_file': c['archivo']}
    if not lemma:
        return {**row, 'verdict': 'not checked', 'reason': 'lemma not located'}
    if category == matching.OMISSION:
        return _omission(c, row, lemma)
    m = _AT.match(row['at'])
    if not m:
        return {**row, 'verdict': 'not checked', 'reason': 'no address'}
    ref, o1, o2 = m.group(1), int(m.group(2)), int(m.group(3) or m.group(2))
    file, pnum = ref.rsplit(':', 1)
    if file not in files():
        return {**row, 'verdict': 'not checked', 'reason': 'file not linked'}
    pi = page_index(file).get(int(pnum))
    if pi is None:
        return {**row, 'verdict': 'not checked', 'reason': 'page not in source'}
    _, _, to_theirs, tokens = page_map(file, pi)
    span = [to_theirs.get(o) for o in range(o1, o2 + 1)]
    if any(s is None for s in span):
        return {**row, 'verdict': 'not checked', 'reason': 'address not paired'}
    entries = {e for e, _ in span}
    if len(entries) != 1:
        return {**row, 'verdict': 'not checked', 'reason': 'address across entries'}
    ei = entries.pop()
    key = f'{pi}:{ei}'
    why = usable(file, key)
    row['their_key'] = f'{file}/{key}'
    if why:
        return {**row, 'verdict': 'not usable', 'reason': why}
    row['their_book'] = ';'.join(b[0] for b in links(file)[key]['c'])
    if not links(file)[key]['c']:
        return {**row, 'verdict': 'no counterpart', 'reason': 'their link has no CST span'}
    if not _book_ok(file, key, c['archivo']):
        return {**row, 'verdict': 'other place', 'reason': 'their CST book is not this file'}
    t1, t2 = min(t for _, t in span), max(t for _, t in span)
    over = [d for d in _their_diffs(file, key)
            if (d[0] < d[1] and d[0] <= t2 and d[1] > t1)
            or (d[0] == d[1] and t1 <= d[0] <= t2 + 1)]
    if not over:
        return {**row, 'verdict': 'no difference there',
                'reason': 'their alignment finds BJT = CST at these words'}
    want = same_letters(lemma)
    if category == matching.ADDITION:
        anchor = same_letters(lemma.split()[-1])
        ok = [d for d in over if same_letters(roman(d[2])) in ('', anchor, want)]
    else:
        ok = [d for d in over if same_letters(roman(d[2])) == want]
    d = (ok or over)[0]
    row.update(their_bjt=' '.join(tokens[ei][d[0]:d[1]]), their_cst=roman(d[2]))
    if ok:
        same = d[0] == t1 and d[1] == t2 + 1
        return {**row, 'verdict': 'same', 'reason': 'same words' if same else 'overlapping words'}
    joined = same_letters(' '.join(roman(x[2]) for x in over))
    if joined == want:
        return {**row, 'verdict': 'same', 'reason': 'their differences together'}
    if want and joined and (want in joined or joined in want):
        return {**row, 'verdict': 'partly', 'reason': 'their CST reading contains or is contained in our lemma'}
    return {**row, 'verdict': 'other reading', 'reason': 'their CST reading is not our lemma'}


def _omission(c, row, lemma):
    raw = copy_check._file(c['archivo'])[0]
    m = _FACS.search(raw[c['_ini']:c['_fin']])
    if not m:
        return {**row, 'verdict': 'not checked', 'reason': 'no Ce-facs'}
    file, pnum = m.group(1), int(m.group(2))
    if file not in files():
        return {**row, 'verdict': 'not checked', 'reason': 'file not linked'}
    pi = page_index(file).get(pnum)
    if pi is None:
        return {**row, 'verdict': 'not checked', 'reason': 'page not in source'}
    want = same_letters(lemma)
    entries = source(file)['pages'][pi]['pali']['entries']
    found, contained, unusable = [], [], collections.Counter()
    for ei, e in enumerate(entries):
        key = f'{pi}:{ei}'
        if key not in links(file):
            continue
        why = usable(file, key)
        if why:
            unusable[why] += 1
            continue
        if not _book_ok(file, key, c['archivo']):
            continue
        for d in _their_diffs(file, key):
            got = same_letters(roman(d[2]))
            if d[0] == d[1] and got == want:
                found.append((key, d))
            elif want and want in got:
                # their omission is larger, or the words are inside a
                # difference of theirs where the BJT has something else
                contained.append((key, d))
    row['at'] = f'{file}:{pnum}'
    pick = (found or contained)
    if pick:
        key, d = pick[0]
        row.update(their_key=f'{file}/{key}', their_cst=roman(d[2]))
    if len(found) == 1:
        return {**row, 'verdict': 'same', 'reason': 'one omission of these words on the page'}
    if len(found) > 1:
        return {**row, 'verdict': 'same', 'reason': f'{len(found)} omissions of these words on the page'}
    if contained:
        return {**row, 'verdict': 'partly', 'reason': 'inside a larger difference of theirs'}
    if unusable and not any(usable(file, f'{pi}:{ei}') == '' for ei in range(len(entries))
                            if f'{pi}:{ei}' in links(file)):
        return {**row, 'verdict': 'not usable', 'reason': 'no usable link on the page'}
    return {**row, 'verdict': 'no difference there', 'reason': 'no omission of these words on the page'}


# ─────────────────────────────────────────────── the Cᵉ window of each unit
WINDOW_COLUMNS = ['unit', 'verdict', 'title', 'bjt_heading', 'best_neighbour', 'own_score',
                  'neighbour_score', 'claims']
# the BJT prints the title of an apadāna or a therīgāthā AFTER its text
# (`…apadānaṃ paṭhamaṃ.`): the heading before a verse is the previous one's
NOT_MEASURABLE = ('Tha-ap', 'Thī-ap', 'Thig')


def _nucleus(title: str) -> str:
    """A title without diacritics, spaces and `sutta`/`vagga` endings; the
    ordinals stay, since they tell the suttas of a series apart."""
    import unicodedata
    t = unicodedata.normalize('NFD', title.lower())
    t = ''.join(ch for ch in t if ch.isalpha() or ch == ' ')
    t = re.sub(r'(suttam|suttanta|sutta|vaggo|vagga)\b', '', t)
    return re.sub(r'\s+', '', t)


@functools.lru_cache(maxsize=None)
def heading(file: str, pi: int, ei: int) -> str:
    """The nearest BJT sutta heading at or before entry `ei` of page `pi`."""
    pages = source(file)['pages']
    p, e = pi, ei
    while p >= 0:
        ents = pages[p]['pali']['entries']
        for k in range(min(e, len(ents) - 1), -1, -1):
            x = ents[k]
            if x.get('type') in bjt.TITLES and 'sutta' in roman(x['text']).lower():
                return roman(x['text'])
        p, e = p - 1, 10 ** 9
    return ''


def windows(rows: list) -> list:
    """Per unit of DN/MN/SN/AN: is the BJT sutta title over the words its
    Cᵉ readings and additions point at its own (`own`), that of one of the
    two rows before or after in the table (`neighbour`), or neither by ten
    points (`undecided`)?  Titles differ between the editions by design, so
    `neighbour` asks for confirmation from the contrast (`main` prints it)."""
    from rapidfuzz import fuzz
    path = os.path.join(ROOT, 'data', 'derived', 'foureditions.tsv')
    with open(path) as fh:
        table = list(csv.DictReader(fh, delimiter='\t'))
    order = {r['id']: k for k, r in enumerate(table)}
    heads = collections.defaultdict(collections.Counter)
    for r in rows:
        m = _AT.match(r['at'] or '')
        if not m or r['class'] == 'omisión' or r['unit'].split()[0] in NOT_MEASURABLE:
            continue
        file, pnum = m.group(1).rsplit(':', 1)
        if file not in files():
            continue
        pi = page_index(file).get(int(pnum))
        th = page_map(file, pi)[2].get(int(m.group(2))) if pi is not None else None
        if th is not None:
            heads[r['unit']][heading(file, pi, th[0])] += 1
    out = []
    for unit, hs in heads.items():
        if unit not in order:
            continue
        h, k = hs.most_common(1)[0][0], order[unit]
        own = fuzz.ratio(_nucleus(table[k]['title']), _nucleus(h))
        near = [(fuzz.ratio(_nucleus(table[j]['title']), _nucleus(h)), table[j]['id'])
                for j in (k - 2, k - 1, k + 1, k + 2)
                if 0 <= j < len(table) and table[j]['book'] == table[k]['book']]
        best, best_id = max(near) if near else (0, '')
        verdict = ('own' if own >= 80 and own >= best + 10 else
                   'neighbour' if best >= 80 and best >= own + 10 else 'undecided')
        out.append({'unit': unit, 'verdict': verdict, 'title': table[k]['title'], 'bjt_heading': h,
                    'best_neighbour': best_id, 'own_score': round(own), 'neighbour_score': round(best),
                    'claims': sum(hs.values())})
    return out


def claims(sample: bool) -> list:
    """The Cᵉ claims to contrast: those of the precision sample, or all of
    the XML files whose BJT files are linked."""
    if sample:
        out = []
        for r in copy_check.sample_rows():
            if r['witness'] != 'Ce':
                continue
            unit, note, _ = r['key'].split('|')
            out += [c for c in copy_check._claim(unit, note, 'Ce')]
        return out
    out = []
    for name in copy_check.xml_notes.archivos():
        stem = name[:-len('.mul.xml')]
        if not re.match(r's0[1-4]|s0509m|s0510m', stem):
            continue
        for c in copy_check._file(stem)[1]:
            if c['edicion'] == 'Ce' and not c['aparato'] and c['clase'] in copy_check.CATEGORY:
                out.append(c)
    return out


def run(sample: bool) -> list:
    return [contrast_claim(c) for c in claims(sample)]


def _write(rows, name, columns=COLUMNS):
    path = os.path.join(OUT, name)
    with open(path, 'w', newline='') as fh:
        w = csv.DictWriter(fh, columns, delimiter='\t', extrasaction='ignore')
        w.writeheader()
        w.writerows(rows)
    return path


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--descarga' in argv:
        download()
        return
    if '--coordenadas' in argv:
        for k, v in sorted(coordinates().items()):
            print(f'{k}\t{v}')
        return
    if '--ventanas' in argv:
        with open(os.path.join(OUT, 'cst_links_contrast.tsv')) as fh:
            rows = list(csv.DictReader(fh, delimiter='\t'))
        ws = windows(rows)
        print(_write(ws, 'cst_links_windows.tsv', WINDOW_COLUMNS))
        of = {w['unit']: w['verdict'] for w in ws}
        judged = ('same', 'partly', 'other reading', 'no difference there', 'other place')
        for k, v in sorted(collections.Counter(
                (w['unit'].split()[0], w['verdict']) for w in ws).items()):
            print('\t'.join(k) + f'\t{v}')
        for v, c in sorted(collections.Counter((of.get(r['unit']), r['verdict']) for r in rows
                                               if r['unit'] in of and r['class'] != 'omisión'
                                               and r['verdict'] in judged).items(), key=str):
            print(f'{v[0]}\t{v[1]}\t{c}')
        return
    sample = '--muestra' in argv
    rows = run(sample)
    path = _write(rows, 'cst_links_sample.tsv' if sample else 'cst_links_contrast.tsv')
    print(path)
    for k, v in sorted(collections.Counter((r['class'], r['concordance'], r['verdict'])
                                           for r in rows).items()):
        print('\t'.join(k) + f'\t{v}')


if __name__ == '__main__':
    main()
