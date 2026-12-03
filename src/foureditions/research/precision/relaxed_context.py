"""Phase 4, trial of 2026-11-14: the context with its diacritics relaxed.

Jorge: «sí, prueba el punto 1 con su control negativo».  The 85 Eᵉ rows of
`scan_results_ee_600.tsv` are judged again on every machine reading already
frozen for their pages (Tesseract IAST at 300 dpi and the 600 dpi reader;
Mistral at 200 and at 600 dpi; F, the union of the last two), with the phase 2
rule changed in one point:

- **strict**: the letters the claim says Eᵉ prints — the reading, or the added
  text — must stand letter for letter, diacritics included;
- **relaxed**: every other letter of the hypothesis (the two context words on
  each side, the lemma an addition hangs after) is compared without its
  diacritics (`ā` = `a`, `ṃ` = `m`, `ṭ` = `t`…).  No letter may be missing or
  added.

The base's hypothesis is judged the same way, with the lemma strict.  match:
the claim's hypothesis once and the base's never, on any engine, with the base's
context or the witness's (`scan_check_ee.witness_context`).  The guards of phase
4 stay (notation only, only a diacritic).  Nothing is written on the published
results; this writes `scan_results_ee_relaxed.tsv`.

Negative controls, both must give 0:

- **other pages**: each claim searched in the readings of the pages of the next
  five rows (another site of the corpus);
- **altered letter**: each reading or addition with one letter of its strict
  part changed to another base letter, searched in its own pages.

    python -m foureditions.research.precision.relaxed_context
"""
import csv
import io
import json
import os
import sys
import unicodedata
from collections import Counter

from foureditions.rendering import ocr_auto, ocr_pts
from foureditions.research.precision import matching, scan_check_ee as sce

OUT_DIR = sce.OUT_DIR
SOURCE = os.path.join(OUT_DIR, 'scan_results_ee_600.tsv')
OUT = os.path.join(OUT_DIR, 'scan_results_ee_relaxed.tsv')
ENGINES = ('T600', 'M600', 'F600', 'T300', 'M200')


def fold(s: str) -> str:
    """Each letter without its diacritics; the length does not change."""
    return ''.join(unicodedata.normalize('NFD', c)[0] for c in s)


def zones(category, left, lemma, content, right):
    """(claim's hypothesis, its strict span), (base's hypothesis, its strict span)."""
    claim_h, base_h = matching.hypotheses(category, left, lemma, content, right)
    L = len(matching.letters(left))
    if category == matching.READING:
        return (claim_h, (L, L + len(matching.letters(content)))), \
               (base_h, (L, L + len(matching.letters(lemma))))
    if category == matching.ADDITION:
        k = L + len(matching.letters(lemma))
        return (claim_h, (k, k + len(matching.letters(content)))), (base_h, (k, k))
    return (claim_h, (L, L)), (base_h, (L, L + len(matching.letters(lemma))))


def count(piece: str, hyp: str, strict) -> int:
    """Occurrences of `hyp` in `piece`, diacritics ignored outside `strict`."""
    if not hyp:
        return 0
    a, b = strict
    fp, fh = fold(piece), fold(hyp)
    n, i = 0, fp.find(fh)
    while i != -1:
        if piece[i + a:i + b] == hyp[a:b]:
            n += 1
        i = fp.find(fh, i + 1)
    return n


def judge(category, left, lemma, content, right, pieces):
    if matching.notation_only(category, lemma, content):
        return sce.PENDING, 'notation only'
    if category == matching.READING and ocr_auto.only_loses_diacritic(content, lemma):
        return sce.PENDING, 'only diacritic'
    if not left and not right:
        return sce.PENDING, 'no context'
    (ch, cs), (bh, bs) = zones(category, left, lemma, content, right)
    c = sum(count(p, ch, cs) for p in pieces)
    b = sum(count(p, bh, bs) for p in pieces)
    if c == 1 and b == 0:
        return sce.MATCH, ''
    if b == 1 and c == 0:
        return sce.PENDING, 'OCR reads the base'
    if c == 0 and b == 0:
        return sce.PENDING, 'context absent in OCR'
    if c > 1 or b > 1:
        return sce.PENDING, 'context repeated in OCR'
    return sce.PENDING, 'both hypotheses in OCR'


def _frozen(path, page):
    try:
        with open(path, encoding='utf-8') as fh:
            return (json.load(fh).get(str(page)) or {}).get('texto', '')
    except FileNotFoundError:
        return ''


def readings(volume: str, page: int) -> dict:
    """Every frozen machine reading of a page, by engine (no OCR is run)."""
    name = volume.replace(' ', '-') + '.json'
    t600 = _frozen(ocr_auto._path_t(volume), page)
    m600 = _frozen(ocr_auto._path_m(volume), page)
    out = {'T600': ocr_auto.mechanical(t600) if t600 else '',
           'M600': m600,
           'T300': ocr_auto.mechanical(_frozen(os.path.join(ocr_pts.TARGET, 'tesseract', name), page)),
           'M200': _frozen(os.path.join(ocr_pts.TARGET, name), page)}
    out['F600'] = ocr_auto.union(out['T600'], ocr_auto.mechanical(m600)) if t600 and m600 else ''
    return out


def pieces_of(row, engine):
    v = row['volume']
    return [c for p in row['pages'].split() for c in sce.chunks(readings(v, int(p))[engine], v) if c]


def _alter(content: str):
    """`content` with one letter of its letters changed to another base letter."""
    t = matching.letters(content)
    for i, ch in enumerate(t):
        for sub in 'kpstn' if ch in matching.VOWELS else 'aiu':
            if fold(sub) != fold(ch):
                return t[:i] + sub + t[i + 1:]
    return None


def run(log=print):
    with open(SOURCE, encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh, delimiter='\t'))
    scanned = [r for r in rows if r['verdict'] != sce.NO_SCAN and r['volume']]
    out, ctrl_other, ctrl_alter = [], Counter(), Counter()
    for k, r in enumerate(rows):
        res = dict(r, relaxed_verdict=r['verdict'], relaxed_reason='', relaxed_engine='',
                   relaxed_context='')
        if r['verdict'] == sce.NO_SCAN or not r['volume']:
            out.append(res)
            continue
        cat = sce.CATEGORY[r['stratum'].split('-')[0]]
        unit, note, witness = r['key'].split('|')
        ctxs = [('base', r['left'], r['right'])]
        wc = sce.witness_context(unit, note, witness)
        if wc:
            ctxs.append(('witness', wc[0], wc[1]))
        verdict = None
        for engine in ENGINES:
            pcs = pieces_of(r, engine)
            if not pcs:
                continue
            for name, left, right in ctxs:
                v = judge(cat, left, r['lemma'], r['content'], right, pcs)
                if v[0] == sce.MATCH:
                    verdict = (v[0], '', engine, name)
                    break
                verdict = verdict or (v[0], v[1], '', '')
            if verdict and verdict[0] == sce.MATCH:
                break
        if verdict:
            res.update(relaxed_verdict=verdict[0], relaxed_reason=verdict[1],
                       relaxed_engine=verdict[2], relaxed_context=verdict[3])
        res['review'] = sce.review_of(cat, r['content'], res['relaxed_verdict'])
        out.append(res)
        # controls
        i = scanned.index(r)
        others = [scanned[(i + d) % len(scanned)] for d in range(1, 6)]
        for o in others:
            pcs = [c for e in ENGINES for c in pieces_of(o, e)]
            for name, left, right in ctxs:
                (ch, cs), _ = zones(cat, left, r['lemma'], r['content'], right)
                ctrl_other['tried'] += 1
                if sum(count(p, ch, cs) for p in pcs):
                    ctrl_other['found'] += 1
                    ctrl_other[f'{r["key"]} in {o["key"]}'] += 1
        if cat in (matching.READING, matching.ADDITION):
            bad = _alter(r['content'])
            if bad:
                pcs = [c for e in ENGINES for c in pieces_of(r, e)]
                for name, left, right in ctxs:
                    (ch, cs), _ = zones(cat, left, r['lemma'], bad, right)
                    ctrl_alter['tried'] += 1
                    if sum(count(p, ch, cs) for p in pcs):
                        ctrl_alter['found'] += 1
                        ctrl_alter[r['key']] += 1
        log(f"{k + 1}/{len(rows)} {r['key']} {res['relaxed_verdict']} {res['relaxed_engine']}")
    columns = list(rows[0]) + ['relaxed_verdict', 'relaxed_reason', 'relaxed_engine',
                               'relaxed_context']
    buf = io.StringIO()
    w = csv.DictWriter(buf, columns, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(out)
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write(buf.getvalue())
    return out, ctrl_other, ctrl_alter


def main(argv=None):
    out, other, alter = run(log=lambda *_: None)
    print('relajada:', Counter(r['relaxed_verdict'] for r in out))
    print('por motor:', Counter(r['relaxed_engine'] for r in out if r['relaxed_verdict'] == sce.MATCH))
    print('control, otras páginas:', other['found'], 'de', other['tried'])
    print('control, letra alterada:', alter['found'], 'de', alter['tried'])
    for k, v in list(other.items()) + list(alter.items()):
        if k not in ('tried', 'found'):
            print('  ', k, v)
    return 0


if __name__ == '__main__':
    sys.exit(main())
