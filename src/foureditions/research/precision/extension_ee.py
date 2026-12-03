"""Amendment of 2026-11-14 to docs/planes/PLAN-precision-afirmaciones.md: more Eᵉ readings.

Jorge: «el intervalo es demasiado ancho»; «sí, hazlo con 150».  Readings are 91 %
of the Eᵉ claims and the sample decided 18 of them, so they fix the interval.
This draws more Eᵉ readings and checks them against the scan with the rule of
the relaxed-context amendment (`relaxed_context`), unchanged.

- **Draw** (registered in the plan before running): the C0 frame and the
  sample's seed (`sampling.read_frame`, `sampling.SAMPLE_SEED`); within each
  reading stratum, in ascending hash order over all witnesses, the Eᵉ claims of
  rank above `sampling.PER_STRATUM` — the reserve's first, since they are the
  first of that order —, `SIZES` of them, a fixed size.
- **Mapping**: each one onto the current XML by content (`remap.remap`); what is
  not matched one to one is reported and left out of the count.
- **Lemma, content, context, cited page**: `copy_check.check` on the current XML.
- **Scan**: the cited page and the previous and next (`ocr_pts.donde`), read by
  T at 600 dpi (local, frozen); judged on every frozen machine reading
  (`relaxed_context.readings`), with the base's context and the witness's;
  M (Mistral, 600 dpi; API, frozen) is read on every row too (Jorge, same day:
  «usa el método mixto con mistral, dio mejor resultado»), and the mixed reader
  F (T with M's diacritics, `ocr_auto.union`) is tried first.  match only letter for letter in what the claim
  says Eᵉ prints, the base's hypothesis never read; everything else pending.
- **Controls**, as `relaxed_context`: each claim searched in the pages of the
  next five rows, and with one letter of its reading altered in its own pages.

    python -m foureditions.research.precision.extension_ee

Writes `extension_ee.tsv`; nothing published is touched.  With `--c0`, writes
`pending_c0_ee.tsv`: the pending Eᵉ claims of sample C0 (see `c0_pending`).
"""
import collections
import csv
import io
import os
import sys

from foureditions.rendering import ocr_auto, ocr_pts
from foureditions.research.precision import (copy_check as cc, matching,
                                             relaxed_context as rc, remap,
                                             sampling, scan_check_ee as sce)

OUT = os.path.join(sampling.OUT_DIR, 'extension_ee.tsv')
ORDER = ('F600',) + tuple(e for e in rc.ENGINES if e != 'F600')
SIZES = {'reading-triple': 110, 'reading-double': 70}
COLUMNS = ['stratum', 'rank', 'key', 'c0_key', 'remap', 'copy_verdict', 'verdict', 'reason',
           'engine', 'context', 'review', 'lemma', 'content', 'left', 'right', 'volume',
           'pages', 'window']


def draw():
    """The registered draw: (stratum, rank, row) in order."""
    rows, _ = sampling.read_frame()
    out = []
    for stratum, size in SIZES.items():
        ranked = sorted((dict(r, hash=sampling.digest(sampling.SAMPLE_SEED, r['key']))
                         for r in rows if r['stratum'] == stratum), key=lambda r: r['hash'])
        taken = [dict(r, rank=k) for k, r in enumerate(ranked, 1)
                 if k > sampling.PER_STRATUM and r['witness'] == 'Ee'][:size]
        out.extend(taken)
    return out


def _judge(row, ctxs, pages):
    """(verdict, reason, engine, context) on every frozen machine reading."""
    cat = matching.READING
    verdict = None
    for engine in ORDER:
        pcs = [c for p in pages for c in sce.chunks(rc.readings(row['volume'], p)[engine],
                                                     row['volume']) if c]
        if not pcs:
            continue
        for name, left, right in ctxs:
            v = rc.judge(cat, left, row['lemma'], row['content'], right, pcs)
            if v[0] == sce.MATCH:
                return v[0], '', engine, name
            verdict = verdict or (v[0], v[1], '', '')
    return verdict or (sce.PENDING, 'no reading', '', '')


def check(r, log=print):
    out = {'stratum': r['stratum'], 'rank': r['rank'], 'c0_key': r['c0_key'],
           'key': r['key'], 'remap': r['remap']}
    if not r['remap'].startswith(remap.CONTENT):
        out.update(verdict='out', reason='not mapped onto the current XML')
        return out
    c = cc.check(r)
    out.update(copy_verdict=c['verdict'], lemma=c.get('lemma', ''), content=c.get('content', ''),
               left=c.get('left', ''), right=c.get('right', ''), window=c.get('window', ''))
    site = sce.cited_page(c)
    if site is None or not c.get('lemma'):
        out.update(verdict=sce.PENDING, reason='no site in phase 3')
        return out
    volume, page = site
    pages = [p for p in (page - 1, page, page + 1) if p > 0 and ocr_pts.donde(volume, p)]
    out.update(volume=volume, pages=' '.join(map(str, pages)))
    if page not in pages:
        out.update(verdict=sce.NO_SCAN, reason='no scan of the cited page')
        return out
    unit, note, witness = r['key'].split('|')
    ctxs = [('base', out['left'], out['right'])]
    wc = sce.witness_context(unit, note, witness)
    if wc:
        ctxs.append(('witness', wc[0], wc[1]))
    for p in pages:                                   # T and M at 600 dpi, frozen
        for engine in ('T', 'M'):
            try:
                ocr_auto.texto(engine, volume, p)
            except ocr_auto.NoScan:
                pass
    v = _judge(out, ctxs, pages)
    out.update(verdict=v[0], reason=v[1], engine=v[2], context=v[3])
    out['review'] = sce.review_of(matching.READING, out['content'], v[0])
    out['_ctxs'] = ctxs
    return out


def controls(results):
    """Other pages and altered letter, as `relaxed_context.run`."""
    scanned = [x for x in results if x.get('_ctxs') and x['verdict'] in (sce.MATCH, sce.PENDING)]
    other, alter = collections.Counter(), collections.Counter()
    pieces = lambda x: [c for e in rc.ENGINES for p in x['pages'].split()
                        for c in sce.chunks(rc.readings(x['volume'], int(p))[e], x['volume']) if c]
    for i, r in enumerate(scanned):
        for d in range(1, 6):
            o = scanned[(i + d) % len(scanned)]
            pcs = pieces(o)
            for _, left, right in r['_ctxs']:
                (ch, cs), _ = rc.zones(matching.READING, left, r['lemma'], r['content'], right)
                other['tried'] += 1
                if sum(rc.count(p, ch, cs) for p in pcs):
                    other['found'] += 1
                    other[f"{r['key']} in {o['key']}"] += 1
        bad = rc._alter(r['content'])
        if bad:
            pcs = pieces(r)
            for _, left, right in r['_ctxs']:
                (ch, cs), _ = rc.zones(matching.READING, left, r['lemma'], bad, right)
                alter['tried'] += 1
                if sum(rc.count(p, ch, cs) for p in pcs):
                    alter['found'] += 1
                    alter[r['key']] += 1
    return other, alter


C0_OUT = os.path.join(sampling.OUT_DIR, 'pending_c0_ee.tsv')
#: read on the scan by Jorge before (amendment «contexto relajado»)
C0_READ = {'MN 128|31|Ee', 'MN 82|30|Ee', 'Vibh I.1|95|Ee', 'Vibh I.12|219|Ee',
           'Kv I.125|17|Ee', 'Kv I.133|8|Ee'}


def c0_pending():
    """The Eᵉ claims of sample C0 the relaxed-context rule left pending, on the
    current XML, in the columns of `extension_ee.tsv` (Jorge, 2026-11-14: «sí,
    añade las 11 a la página»): `remap`, then `copy_check` for the current lemma,
    content and context; no OCR is run."""
    sample = {r['key']: r for r in csv.DictReader(
        open(os.path.join(sampling.OUT_DIR, 'sample.tsv'), encoding='utf-8'), delimiter='\t')}
    relaxed = list(csv.DictReader(open(os.path.join(sampling.OUT_DIR, 'scan_results_ee_relaxed.tsv'),
                                       encoding='utf-8'), delimiter='\t'))
    keep = {r['key']: r for r in relaxed
            if r['volume'] and r['relaxed_verdict'] not in (sce.MATCH, sce.NO_SCAN)
            and r['key'] not in C0_READ}
    rows = [dict(sample[k]) for k in keep]
    for r in rows:
        r['c0_key'] = r['key']
    out = []
    for r in remap.remap(rows):
        if r['remap'] == 'removed from XML':
            continue
        c = cc.check(r)
        old = keep[r['c0_key']]
        site = sce.cited_page(c)
        volume, page = site if site else (old['volume'], 0)
        pages = [p for p in (page - 1, page, page + 1) if p > 0 and ocr_pts.donde(volume, p)] \
            if page else [int(p) for p in old['pages'].split()]
        out.append({'stratum': r['stratum'], 'rank': r.get('rank', ''), 'key': r['key'],
                    'c0_key': r['c0_key'], 'remap': r['remap'], 'copy_verdict': c['verdict'],
                    'verdict': sce.PENDING, 'reason': old['relaxed_reason'],
                    'lemma': c.get('lemma', '') or old['lemma'],
                    'content': c.get('content', '') or old['content'],
                    'left': c.get('left', '') or old['left'], 'right': c.get('right', '') or old['right'],
                    'volume': volume, 'pages': ' '.join(map(str, pages)),
                    'window': c.get('window', '') or f'PTS {volume} {page}'})
    with open(C0_OUT, 'w', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
        w.writeheader()
        w.writerows(out)
    return out


def main(argv=None):
    if (argv if argv is not None else sys.argv[1:]) == ['--c0']:
        for r in c0_pending():
            print(r['key'], r['remap'], r['stratum'], r['lemma'], '→', r['content'], r['volume'], r['pages'])
        return 0
    drawn = draw()
    for r in drawn:
        r['c0_key'] = r['key']
    mapped = remap.remap(drawn)
    results = []
    for k, r in enumerate(mapped, 1):
        x = check(r)
        results.append(x)
        print(f"{k}/{len(mapped)} {x['stratum']} {x['key']} {x['verdict']} {x.get('engine', '')}"
              f" {x.get('reason', '')}", flush=True)
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(results)
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write(buf.getvalue())
    other, alter = controls(results)
    for s in SIZES:
        print(s, collections.Counter(x['verdict'] for x in results if x['stratum'] == s))
    print('control, otras páginas:', other['found'], 'de', other['tried'])
    print('control, letra alterada:', alter['found'], 'de', alter['tried'])
    for k, v in list(other.items()) + list(alter.items()):
        if k not in ('tried', 'found'):
            print('  ', k, v)
    return 0


if __name__ == '__main__':
    sys.exit(main())
