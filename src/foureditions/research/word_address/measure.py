"""Phase A of docs/planes/PLAN-direccion-por-palabra.md: measure before touching the collation.

Three measurements, none of which changes the collation or the verification
(the collation is run through its public entry points, with one function
replaced in this process only):

1. `page_numbering`: does numbering words page by page, as the module
   delivers each page, reproduce the witness window the collation works on?
2. `raw_map`: inside a page, can each normalised word be traced back to one
   token of the edition's raw text?  (A prototype of what each source module
   would own in phase B.)
3. `addresses`: when the collation aligns a lemma with a witness word, does
   the address `page:ordinal` of that word, read back from the module's
   page, carry the reading the note claims?  Measured by replacing
   `collate.witness_pages` with a version that returns `page#ordinal` instead
   of `page`, so the collation stores the ordinal where it already stores the
   page; nothing else runs differently.

    python -m foureditions.research.word_address.measure --pages    # 1 (+ 3's prerequisite)
    python -m foureditions.research.word_address.measure --raw      # 2
    python -m foureditions.research.word_address.measure --addresses  # 3
"""
import argparse
import collections
import csv
import json
import os
import re
import sys
import time

# Use the same compact collation engines as the production XML driver.
# Explicit environment settings still take precedence.
os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')

from foureditions.alignment import collate, pali_norm as pn, sequences
from foureditions.config.runtime import workspace_root
from foureditions.research.precision import matching

OUT_DIR = os.path.join(workspace_root(), 'research', 'word_address')
SAMPLE_RESULTS = os.path.join(workspace_root(), 'research', 'precision', 'copy_results.tsv')

#: The pilot's units (research/precision/pilot_results.tsv) and twenty more,
#: one or two per book, of moderate size.
UNITS = ['Snp 5.1', 'Vin III.1', 'DN 16', 'Paṭṭh VI.16', 'Paṭṭh VI.10', 'Kv I.6',
         'SN 12.2', 'Paṭṭh IV.1', 'Snp 2.7',
         'MN 10', 'DN 2', 'SN 56.11', 'AN 4.10', 'Snp 1.1', 'Ud 1.1', 'Iti 1', 'Vv 1',
         'Pv 1', 'Thag 1.1', 'Thig 1.1', 'Khp 5', 'Ja 1', 'Vin I.2', 'Dhs I.2',
         'Kv I.1', 'Mil 3.1.1', 'Nett 1', 'Peṭ 17.1', 'Bv 1', 'Cp 1', 'Ps 1.1',
         'Nidd I 1', 'Nidd II 5', 'Tha-ap 1', 'Thī-ap 1']
#: `Paṭṭh V.1` (the pilot's tenth unit, 1,979+ notes) is left out of the
#: collation runs for its size; it is in the raw-map sample through its page.

EDITION_OF = {'pts': 'Ee', 'bjt': 'Ce', 'se': 'Se', 'ms': 'Ms'}


def _words(text):
    return (text or '').split()


def _same(a, b):
    return a.lower() == b.lower()


def _diff_count(a, b):
    """Words of `a` not matched in `b` and vice versa (case-insensitive)."""
    la, lb = [w.lower() for w in a], [w.lower() for w in b]
    matched = sum(n for _, _, n in sequences.blocks(la, lb))
    return len(a) - matched, len(b) - matched


# ───────────────────────────────────────── 1. page numbering vs window
def _se_pages(u):
    """(ref, normalised page text) of the Thai pages the unit's span touches."""
    from foureditions.sources import se
    loc = (u.get('se') or {})
    if not loc.get('file') or not loc.get('lines'):
        return []
    a, b = (int(x) for x in str(loc['lines']).split('-')[:2])
    vol = se.volume(loc['file'])
    out = []
    for n, p in sorted(se._pages(vol.filename).items()):
        if p.last_line < a or p.first_line > b:
            continue
        out.append((f'{loc["file"]}:{n}', p.text))
    return out


def page_numbering(units, i):
    """One row per edition of the unit: words in the per-page join, words in
    the collation's window, unmatched on each side."""
    report, sheets = {}, {}
    txt = collate.texts(units, i, report, sheets=sheets)
    u = units[i]
    rows = []
    for e in ('pts', 'bjt', 'ms'):
        if e not in txt or e not in sheets:
            continue
        joined = [w for _, t in sheets[e] for w in _words(t)]
        window = _words(txt[e])
        a, b = _diff_count(joined, window)
        rows.append({'unit': u['id'], 'edition': EDITION_OF[e], 'pages': len(sheets[e]),
                     'joined_words': len(joined), 'window_words': len(window),
                     'unmatched_joined': a, 'unmatched_window': b})
    if 'se' in txt:
        pages = _se_pages(u)
        joined = [w for _, t in pages for w in _words(t)]
        window = _words(txt['se'])
        # the span starts and ends inside a page: the window must be a run inside
        a, b = _diff_count(joined, window)
        rows.append({'unit': u['id'], 'edition': 'Se', 'pages': len(pages),
                     'joined_words': len(joined), 'window_words': len(window),
                     'unmatched_joined': a, 'unmatched_window': b,
                     'note': 'window is a span inside the pages: unmatched_joined is the rest of the pages'})
    return rows


# ───────────────────────────────────────── 2. normalised word → raw token
def raw_map(edition, raw_text, normalised_text, libro=None):
    """Align the per-token normalisation of `raw_text` with the module's
    `normalised_text`.  Returns the list, one entry per normalised word, of
    the raw token it comes from (None when unmatched), plus counts."""
    tokens = raw_text.split()
    per_token = []            # (normalised word, token index)
    for k, tok in enumerate(tokens):
        for w in _words(pn.normalize(tok, edition, fold_case=False, libro=libro)):
            per_token.append((w, k))
    a = [w.lower() for w, _ in per_token]
    b = [w.lower() for w in _words(normalised_text)]
    out = [None] * len(b)
    for i, j, n in sequences.blocks(a, b):
        for k in range(n):
            out[j + k] = tokens[per_token[i + k][1]]
    shared = collections.Counter(k for _, k in per_token)
    multi = sum(1 for (w, k) in per_token if shared[k] > 1)
    return out, {'raw_tokens': len(tokens), 'normalised_words': len(b),
                 'mapped': sum(1 for x in out if x is not None),
                 'words_sharing_a_token': multi}


def _sample_pages():
    """The witness pages cited by the 300 sample claims, by edition."""
    pages = {'Ee': set(), 'Ce': set(), 'Se': set()}
    with open(SAMPLE_RESULTS, encoding='utf-8') as fh:
        for r in csv.DictReader(fh, delimiter='\t'):
            w = r.get('window', '')
            m = re.match(r'PTS (.+) (\d+)$', w)
            if m:
                pages['Ee'].add((m.group(1), int(m.group(2))))
            m = re.search(r'\(([\w-]+):(\d+)\)$', w)
            if m and w.startswith('BJT'):
                pages['Ce'].add((m.group(1), int(m.group(2))))
            m = re.match(r'tailandesa, (.+), p\. (\d+)$', w)
            if m:
                pages['Se'].add((m.group(1), int(m.group(2))))
    return pages


def raw_maps():
    from foureditions.sources import bjt, pts, se
    rows, examples = [], []
    for (book, n) in sorted(_sample_pages()['Ee']):
        try:
            p = pts.page(book, n, laid_out=True)
            norm = pts.text(book, n, n)
        except Exception as e:
            rows.append({'edition': 'Ee', 'page': f'{book} {n}', 'error': f'{type(e).__name__}: {e}'})
            continue
        if not p:
            continue
        out, c = raw_map('pts', p.text, norm, libro=pts.book(book).book_no)
        rows.append({'edition': 'Ee', 'page': f'{book} {n}', **c})
        examples += [('Ee', f'{book} {n}', w) for w, r in zip(_words(norm), out) if r is None][:3]
    for (f, n) in sorted(_sample_pages()['Ce']):
        p = bjt.page(f, n)
        if not p:
            continue
        out, c = raw_map('bjt', p.crudo, p.text)
        rows.append({'edition': 'Ce', 'page': f'{f}:{n}', **c})
        examples += [('Ce', f'{f}:{n}', w) for w, r in zip(_words(p.text), out) if r is None][:3]
    for (f, n) in sorted(_sample_pages()['Se']):
        p = se.page(f, n)
        if not p:
            continue
        out, c = raw_map('se', p.crudo, p.text)
        rows.append({'edition': 'Se', 'page': f'{f}:{n}', **c})
        examples += [('Se', f'{f}:{n}', w) for w, r in zip(_words(p.text), out) if r is None][:3]
    return rows, examples


# ───────────────────────────────────────── 3. addresses from the collation
def addresses(units, i):
    """Phase B: collate the unit as production does and, for every reading
    of a witness with sheets, report the address the collation assigned
    (`Variant.address`) and its check (`literal`, `division`, `transformed`),
    plus a negative control: the same letters looked for three words after
    the address. Silences are listed without address (DECIDE 2)."""
    report, sheets = {}, {}
    txt = collate.texts(units, i, report, sheets=sheets)
    vs = collate.variantes(txt, report, sheets)
    sheet_words = {ref: t.split() for e in ('pts', 'bjt', 'se', 'ms')
                   for ref, t in sheets.get(e, ())}
    rows = []
    for v in vs:
        for s, reading in v.readings.items():
            if s not in ('Ee', 'Ce', 'Se', 'Ms'):
                continue
            row = {'unit': units[i]['id'], 'witness': s, 'base_position': v.position,
                   'lemma': v.base, 'reading': reading,
                   'kind': 'reading' if reading else 'silence'}
            d = (v.address or {}).get(s)
            if not reading:
                row['result'] = 'silence: no address'
            elif not d:
                row['result'] = 'no origin'
            else:
                row['address'] = _fmt(d['start'], d['end'])
                row['result'] = d['check']
                there = collate._sheet_span(sheet_words, d['start'], d['end']) or []
                row['at_address'] = ' '.join(there)
                want = matching.letters(reading)
                r, o = d['start']
                n = max(1, d['end'][1] - o + 1) if d['end'][0] == r else len(reading.split())
                ctrl = matching.letters(' '.join(sheet_words.get(r, [])[o + 2:o + 2 + n + 2]))
                row['control_shifted'] = 'match' if want and ctrl.startswith(want) else 'no match'
            rows.append(row)
    return rows, report


def _fmt(start, end):
    (r1, o1), (r2, o2) = start, end
    if r1 == r2:
        return f'{r1}#{o1}' if o1 == o2 else f'{r1}#{o1}-{o2}'
    return f'{r1}#{o1}..{r2}#{o2}'


# ───────────────────────────────────────── driver
def _units_and_index(uid):
    units = collate._units()
    i = collate.locate(units, uid)
    if i is None or units[i]['id'] != uid:
        raise KeyError(uid)
    return units, i


def _write(name, rows):
    os.makedirs(OUT_DIR, exist_ok=True)
    cols = []
    for r in rows:
        for k in r:
            if k not in cols:
                cols.append(k)
    with open(os.path.join(OUT_DIR, name), 'w', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, cols, delimiter='\t', lineterminator='\n')
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--pages', action='store_true')
    ap.add_argument('--raw', action='store_true')
    ap.add_argument('--addresses', action='store_true')
    ap.add_argument('--units', nargs='*')
    ap.add_argument('--output-dir', help='Output directory; partial runs default to partial/')
    args = ap.parse_args(argv)
    global OUT_DIR
    OUT_DIR = args.output_dir or os.path.join(workspace_root(), 'research', 'word_address',
                                             'partial' if args.units else '')
    units_wanted = args.units or UNITS
    if args.pages:
        rows = []
        for uid in units_wanted:
            try:
                units, i = _units_and_index(uid)
                rows += page_numbering(units, i)
            except Exception as e:
                rows.append({'unit': uid, 'error': f'{type(e).__name__}: {e}'})
            print('pages', uid, file=sys.stderr)
        _write('page_numbering.tsv', rows)
    if args.raw:
        rows, examples = raw_maps()
        _write('raw_map.tsv', rows)
        _write('raw_map_unmatched_examples.tsv',
               [{'edition': e, 'page': p, 'word': w} for e, p, w in examples])
    if args.addresses:
        times = {}
        os.makedirs(OUT_DIR, exist_ok=True)
        columns = ['unit', 'witness', 'base_position', 'kind', 'result', 'lemma',
                   'reading', 'address', 'at_address', 'control_shifted']
        # Keep only one unit in memory and persist each completed unit immediately.
        with open(os.path.join(OUT_DIR, 'addresses.tsv'), 'w', encoding='utf-8') as fh:
            writer = csv.DictWriter(fh, columns, delimiter='\t', lineterminator='\n')
            writer.writeheader()
            for uid in units_wanted:
                t0 = time.monotonic()
                try:
                    units, i = _units_and_index(uid)
                    rows, report = addresses(units, i)
                    writer.writerows(rows)
                    del rows, report
                except Exception as e:
                    writer.writerow({'unit': uid, 'result': f'error: {type(e).__name__}: {e}'})
                fh.flush()
                times[uid] = round(time.monotonic() - t0, 1)
                print('addresses', uid, times[uid], 's', file=sys.stderr)
        with open(os.path.join(OUT_DIR, 'addresses_meta.json'), 'w', encoding='utf-8') as fh:
            json.dump({'seconds_per_unit': times},
                      fh, ensure_ascii=False, indent=1)
    return 0


if __name__ == '__main__':
    sys.exit(main())
