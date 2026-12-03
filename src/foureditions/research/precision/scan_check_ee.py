"""Phase 4 of docs/planes/PLAN-precision-afirmaciones.md: Eᵉ claims against the scan.

Layer B for the PTS: does the printed book carry what the claim says?  For
each Eᵉ claim of the sample, the cited page of the scan and the whole
previous and next page (as phase 3 reads the copy) are read by an OCR engine
(`rendering/ocr_auto.texto`, frozen in `ocr-pts/…` as the API rule asks),
passed through `pali_norm` as PTS text, and judged with the phase 2 rule
(`matching.hypotheses`, `matching.occurrences`): the claim's lemma, content
and two base words on each side are the ones phase 3 used
(`copy_results.tsv`).

Verdicts (the AI does not judge readings, 2026-11-02): **match** only when
the claim's hypothesis is read once, letter for letter, and the base's
never; everything else is **pending**, with its reason — also when the OCR
reads the base's form, since an OCR that reads something else may be the
OCR getting it wrong.  Never «no match».

Two guards on top of the phase 2 rule, both from `ocr_auto`:

- a reading that is the lemma with some diacritic fewer and nothing more is
  pending (`only diacritic`): the OCR loses diacritics, so reading the form
  without it does not show that the book prints it;
- a word of the OCR with a letter Pāli does not use (`ṉ`, `ṣ`, `ã`… after the
  circumflex, acute and Cyrillic look-alikes are translated as `ocr_auto`
  does) breaks the window there: `matching.letters` would drop that letter
  and could join what the book does not join.

    python -m foureditions.research.precision.scan_check_ee --engine T
    python -m foureditions.research.precision.scan_check_ee --engine M --after T
    python -m foureditions.research.precision.scan_check_ee --engine D --after M

`--after X` runs the engine only on what engine X left pending, and carries
the other rows over as they were (their `engine` column says which one
answered).  **D (DeepSeek)** is `ocr_auto.with_deepseek`: Tesseract places the
passage, the crop goes to `deepseek-flash` with the base's context and a gap
where the reading is (the reading is not given), and the module compares
what it transcribes, letter for letter, with the claim's reading or added
text; frozen in `ocr-pts/deepseek/`.  It has no form for an omission (there
is no gap to fill): omissions pending after M stay pending.
"""
import argparse
import csv
import io
import os
import sys
import unicodedata

from foureditions.alignment import pali_norm
from foureditions.rendering import ocr_auto, ocr_pts
from foureditions.research.precision import matching, sampling

OUT_DIR = sampling.OUT_DIR
COPY_RESULTS = os.path.join(OUT_DIR, 'copy_results.tsv')
CATEGORY = {'reading': matching.READING, 'addition': matching.ADDITION,
            'omission': matching.OMISSION}
MATCH, PENDING, NO_SCAN = 'match', 'pending', 'no_scan'
COLUMNS = ['key', 'stratum', 'witness', 'engine', 'verdict', 'reason', 'copy_verdict',
           'lemma', 'content', 'left', 'right', 'claim_hypothesis', 'base_hypothesis',
           'volume', 'pages', 'pages_read', 'read_by_d']


def eligible_rows(path=COPY_RESULTS):
    """The Eᵉ rows of phase 3, with the lemma, content and context it used."""
    with open(path, encoding='utf-8') as fh:
        return [r for r in csv.DictReader(fh, delimiter='\t') if r['witness'] == 'Ee']


def cited_page(row):
    """(volume, page) from phase 3's window citation `PTS <volume> <page>`."""
    parts = row.get('window', '').split()
    if len(parts) < 3 or parts[0] != 'PTS' or not parts[-1].isdigit():
        return None
    return ' '.join(parts[1:-1]), int(parts[-1])


def _foreign(word: str) -> bool:
    return any(unicodedata.category(ch)[0] == 'L' and ch.lower() not in matching.PALI_LETTERS
               for ch in unicodedata.normalize('NFC', word))


def chunks(ocr_text: str, volume: str):
    """The OCR text as letter strings, cut at every word with a non-Pāli letter."""
    t = unicodedata.normalize('NFC', ocr_text).translate(ocr_auto._CIRCUMFLEX)
    t = pali_norm.normalize(t, 'pts', libro=volume)
    out, cur = [], []
    for w in t.split():
        if _foreign(w):
            if cur:
                out.append(matching.letters(' '.join(cur)))
            cur = []
        else:
            cur.append(w)
    if cur:
        out.append(matching.letters(' '.join(cur)))
    return [c for c in out if c]


def judge(category, left, lemma, content, right, pieces):
    """(verdict, reason, claim's hypothesis, base's hypothesis) on the OCR pieces."""
    claim_h, base_h = matching.hypotheses(category, left, lemma, content, right)
    if matching.notation_only(category, lemma, content):
        return PENDING, 'notation only', claim_h, base_h
    if category == matching.READING and ocr_auto.only_loses_diacritic(content, lemma):
        return PENDING, 'only diacritic', claim_h, base_h
    if not left and not right:
        return PENDING, 'no context', claim_h, base_h
    if not pieces:
        return PENDING, 'empty OCR', claim_h, base_h
    c = sum(matching.occurrences(p, claim_h) for p in pieces)
    b = sum(matching.occurrences(p, base_h) for p in pieces)
    if c == 1 and b == 0:
        return MATCH, '', claim_h, base_h
    if b == 1 and c == 0:
        return PENDING, 'OCR reads the base', claim_h, base_h
    if c == 0 and b == 0:
        return PENDING, 'context absent in OCR', claim_h, base_h
    if c > 1 or b > 1:
        return PENDING, 'context repeated in OCR', claim_h, base_h
    return PENDING, 'both hypotheses in OCR', claim_h, base_h


# ───────────────────────── amendment of 2026-11-13: the witness's own context
# (docs/planes/PLAN-defectos-fase4.md, phase 7).  The rule registered in phase
# 2 takes the two context words on each side from the BASE.  Where another
# claim of the same witness in the same unit covers one of them, the book does
# not print the base's word there, and the claim, printed at its site, stayed
# «context absent» (10 of 85).  Amended, dated and declared: the context is
# also built **as the XML says the witness reads it** —the other claim's
# reading in place of its lemma; nothing for an omission; lemma plus added
# text for an addition— and the row matches if, with either context, the
# claim's hypothesis is read once and the base's never.  The published
# `scan_results_ee.tsv` is not touched; this writes
# `scan_results_ee_amended.tsv`.
def _neighbour_text(n):
    from foureditions.research.precision import copy_check as cc
    category = cc.CATEGORY[n['clase']]
    con, problem = cc.content(n, category)
    if problem or con is None:
        return None
    lemma = cc.site(n)[0]
    if not lemma:
        return None
    if category == matching.OMISSION:
        return lemma, ''
    if category == matching.ADDITION:
        return lemma, f'{lemma} {con}'
    return lemma, con


def witness_context(unit, note, witness='Ee', span=400):
    """(left, right) context words of the claim as the witness reads them
    according to the XML, or None when no other claim of the witness touches
    the base's context words."""
    from foureditions.research.precision import copy_check as cc
    found = cc._claim(unit, note, witness)
    if len(found) != 1:
        return None
    c = found[0]
    _, _, plain, starts = cc._file(c['archivo'])
    end = cc._to_plain(starts, c.get('_site', c['_ini']))
    lemma, left, right = cc.site(c)
    if not lemma:
        return None
    k = len(lemma.split())
    n_ctx = cc.CONTEXT_WORDS
    left, right = list(left), list(right)
    changed = False
    others = [n for (u, _, w), ns in cc._INDEX.items() if u == unit and w == witness
              for n in ns if not n['aparato'] and n is not c]
    for n in others:
        e = cc._to_plain(starts, n.get('_site', n['_ini']))
        if abs(e - end) > span or e == end:
            continue
        nt = _neighbour_text(n)
        if nt is None:
            continue
        kn = len(nt[0].split())
        if e < end:
            d = len(cc._letter_words(plain[e:end]))          # words between the two notes
            first, last = d + kn - k, d + 1 - k               # slots back from the lemma, 1 = nearest
            if last < 1 or last > len(left):
                continue
            keep_far = left[:max(0, len(left) - first)]
            keep_near = left[len(left) - last + 1:]
            left = keep_far + nt[1].split() + keep_near
            changed = True
        else:
            d = len(cc._letter_words(plain[end:e]))
            first, last = d - kn + 1, d                       # slots forward, 1 = nearest
            if first < 1 or first > len(right):
                continue
            right = right[:first - 1] + nt[1].split() + right[last:]
            changed = True
    return (' '.join(left), ' '.join(right)) if changed else None


def judge_amended(category, left, lemma, content, right, pieces, context):
    """`judge`, and where it does not match, again with the witness's context."""
    v = judge(category, left, lemma, content, right, pieces)
    if v[0] == MATCH or context is None or v[1] in ('notation only', 'only diacritic'):
        return v + ('',)
    w = judge(category, context[0], lemma, content, context[1], pieces)
    if w[0] == MATCH:
        return w + ('witness context',)
    return v + ('',)


def check(row, engine='T', ocr=ocr_auto.texto):
    out = {k: row.get(k, '') for k in ('key', 'stratum', 'witness', 'lemma', 'content',
                                        'left', 'right')}
    out.update(engine=engine, copy_verdict=row['verdict'])
    site = cited_page(row)
    if site is None or not row.get('lemma'):
        out.update(verdict=PENDING, reason='no site in phase 3')
        return out
    volume, page = site
    pages = [p for p in (page - 1, page, page + 1) if p > 0 and ocr_pts.donde(volume, p)]
    out.update(volume=volume, pages=' '.join(map(str, pages)))
    if page not in pages:
        out.update(verdict=NO_SCAN, reason='no scan of the cited page')
        return out
    texts = []
    for p in pages:
        try:
            texts.append(ocr(engine, volume, p))
        except ocr_auto.NoScan:
            continue
    out['pages_read'] = str(len(texts))
    category = CATEGORY[row['stratum'].split('-')[0]]
    pieces = [c for t in texts for c in chunks(t, volume)]
    # a page's running head and number stand between pages: a site across
    # the page break is not joined, and stays pending
    v, reason, ch, bh = judge(category, row['left'], row['lemma'], row['content'],
                              row['right'], pieces)
    out.update(verdict=v, reason=reason, claim_hypothesis=ch, base_hypothesis=bh)
    return out


def check_d(row):
    """DeepSeek on a reading or an addition: the transcription of the gap."""
    out = dict(row, engine='D')
    category = CATEGORY[row['stratum'].split('-')[0]]
    if category == matching.OMISSION:
        out.update(reason=row['reason'] + '; omission: no gap for D')
        return out
    before = row['left'] + (' ' + row['lemma'] if category == matching.ADDITION else '')
    pages = [int(p) for p in row['pages'].split()]
    site = cited_page(row) or (row['volume'], None)
    order = [site[1]] + [p for p in pages if p != site[1]]
    last = None
    for p in order:
        if p is None:
            continue
        try:
            r = ocr_auto.with_deepseek(row['volume'], p, before, row['content'], row['right'])
        except ocr_auto.NoScan:
            continue
        last = r
        if r['ok'] or 'no sitúa' not in r['motivo']:
            break
    if last and last['ok']:
        out.update(verdict=MATCH, reason='', read_by_d=last['leido'])
    else:
        out.update(reason=(last or {}).get('motivo', 'no scan'),
                   read_by_d=(last or {}).get('leido', ''))
    return out


A_CONTEXT = 'a context word differs in the book'


def amend(path=None):
    """The published results under the amended rule, on the frozen OCR (no
    API).  Rows that matched are carried over.  A pending row is judged again
    with T and then M and the witness's context; one read by the session's AI
    (engine A) that recorded «a context word differs» matches when every
    context word the XML changes stands, letter for letter, in the
    transcription it recorded.  Anything else stays as it was."""
    path = path or os.path.join(OUT_DIR, 'scan_results_ee.tsv')
    with open(path, encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh, delimiter='\t'))
    copy = {r['key']: r for r in eligible_rows()}
    out = []
    for r in rows:
        r = dict(r, amended='')
        if r['verdict'] != PENDING:
            out.append(r)
            continue
        unit, note, witness = r['key'].split('|')
        context = witness_context(unit, note, witness)
        if context is None:
            out.append(r)
            continue
        r['witness_left'], r['witness_right'] = context
        category = CATEGORY[r['stratum'].split('-')[0]]
        site = cited_page(copy[r['key']])
        done = False
        for engine in ('T', 'M'):
            pieces = []
            for p in (site[1] - 1, site[1], site[1] + 1) if site else ():
                if p < 1 or not ocr_pts.donde(site[0], p):
                    continue
                if engine == 'M':                # only what is frozen: no API call
                    saved = ocr_pts.saved(site[0]).get(str(p))
                    if saved:
                        pieces += chunks(saved['texto'], site[0])
                else:
                    pieces += chunks(ocr_auto.texto('T', site[0], p), site[0])
            v = judge_amended(category, r['left'], r['lemma'], r['content'], r['right'],
                              pieces, context)
            if v[0] == MATCH:
                r.update(verdict=MATCH, engine=engine, amended=v[4] or 'base context',
                         claim_hypothesis=v[2], base_hypothesis=v[3])
                done = True
                break
        if not done and r['engine'] == 'A' and r['reason'].startswith(A_CONTEXT) \
                and not matching.notation_only(category, r['lemma'], r['content']):
            base_words = {matching.letters(w) for w in (r['left'] + ' ' + r['right']).split()}
            changed = [matching.letters(w) for w in ' '.join(context).split()
                       if matching.letters(w) not in base_words]
            recorded = matching.letters(r['reason'].translate(ocr_auto._CIRCUMFLEX))
            if changed and all(w in recorded for w in changed):
                r.update(verdict=MATCH, amended='witness context, as transcribed by A')
        out.append(r)
    columns = COLUMNS + ['transcription', 'witness_left', 'witness_right', 'amended']
    buf = io.StringIO()
    w = csv.DictWriter(buf, columns, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(out)
    with open(os.path.join(OUT_DIR, 'scan_results_ee_amended.tsv'), 'w', encoding='utf-8') as fh:
        fh.write(buf.getvalue())
    return out


# ───────────────────────── amendment of 2026-11-14: the 600 dpi reader
# (Jorge: «corre la 1»).  The same 85 Eᵉ rows of phase 3, read again with the
# reader of `ocr_auto` since that day: T (DevaIAST.pli on the scan's own 600
# ppi image, broken lines re-read with IAST, the mechanical rules) and, only
# where T leaves the row pending, M (Mistral on the same image) and then F (T
# with the diacritics Mistral reads): as in phase 4, the row matches when any
# engine reads it.  M is needed on its own: F keeps every letter T loses (the
# union only adds marks), and `DevaIAST.pli` loses the circumflex vowels the old
# prints use (`bhikkhû` → `bhikkh`, Oldenberg's Vinaya, the Dhs), which Mistral
# reads.  Each row is judged with the registered rule and the amended one
# (witness context); the earlier verdicts are carried beside it for the
# comparison.  No reading of the session's AI and no DeepSeek.  Writes
# `scan_results_ee_600.tsv`; nothing published is touched.
#: **A pending row whose words the PTS dictionaries attest is not sent to review**
#: (Jorge, 2026-11-14: «no declares pendientes para revisión si la palabra está
#: atestiguada en pts (ptslib, no gretil)»). For a reading or an addition, every word the
#: claim says Eᵉ prints (`content`) must be `ptslib.es_valida` (the lexicon of the CPD, DOP
#: and PED, not GRETIL's text). The verdict stays «pending»: being a Pāli word does not
#: show that the book prints it at that site; only the review flag changes. An omission
#: has no word of the witness and is always reviewed.
REVIEW, NO_REVIEW = 'review', 'attested in ptslib'


def review_of(category, content, verdict):
    if verdict not in (PENDING,):
        return ''
    if category == matching.OMISSION:
        return REVIEW
    from foureditions.alignment import ptslib
    words = [w for w in content.split() if any(ch.isalpha() for ch in w)]
    return NO_REVIEW if words and all(ptslib.es_valida(w) for w in words) else REVIEW


def rerun_600(engines=('T', 'M', 'F'), ocr=ocr_auto.texto, log=print):
    def frozen(path):
        try:
            with open(os.path.join(OUT_DIR, path), encoding='utf-8') as fh:
                return {r['key']: r for r in csv.DictReader(fh, delimiter='\t')}
        except FileNotFoundError:
            return {}
    before, amended = frozen('scan_results_ee.tsv'), frozen('scan_results_ee_amended.tsv')
    out = []
    rows = eligible_rows()
    for k, row in enumerate(rows, 1):
        r = {c: row.get(c, '') for c in ('key', 'stratum', 'witness', 'lemma', 'content',
                                         'left', 'right')}
        old, old_am = before.get(row['key'], {}), amended.get(row['key'], {})
        r.update(before_verdict=old.get('verdict', ''), before_engine=old.get('engine', ''),
                 before_amended_verdict=old_am.get('verdict', ''),
                 before_amended_engine=old_am.get('engine', ''))
        site = cited_page(row)
        if site is None or not row.get('lemma'):
            r.update(verdict=PENDING, reason='no site in phase 3', amended_verdict=PENDING)
            out.append(r)
            continue
        volume, page = site
        pages = [p for p in (page - 1, page, page + 1) if p > 0 and ocr_pts.donde(volume, p)]
        r.update(volume=volume, pages=' '.join(map(str, pages)))
        if page not in pages:
            r.update(verdict=NO_SCAN, reason='no scan of the cited page', amended_verdict=NO_SCAN)
            out.append(r)
            continue
        category = CATEGORY[row['stratum'].split('-')[0]]
        unit, note, witness = row['key'].split('|')
        context = witness_context(unit, note, witness)
        for engine in engines:
            texts = []
            for p in pages:
                try:
                    texts.append(ocr(engine, volume, p))
                except ocr_auto.NoScan:
                    continue
            pieces = [c for t in texts for c in chunks(t, volume)]
            v = judge(category, row['left'], row['lemma'], row['content'], row['right'], pieces)
            a = judge_amended(category, row['left'], row['lemma'], row['content'],
                              row['right'], pieces, context)
            r.update(engine=engine, pages_read=str(len(texts)), verdict=v[0], reason=v[1],
                     claim_hypothesis=v[2], base_hypothesis=v[3], amended_verdict=a[0],
                     amended_reason=a[1], amended=a[4])
            if a[0] == MATCH:
                break
        r['review'] = review_of(category, row['content'], r['amended_verdict'])
        out.append(r)
        log(f'{k}/{len(rows)} {row["key"]} {r["engine"]} {r["verdict"]} / {r["amended_verdict"]}')
    columns = ['key', 'stratum', 'witness', 'engine', 'verdict', 'reason', 'amended_verdict',
               'amended_reason', 'amended', 'review', 'before_verdict', 'before_engine',
               'before_amended_verdict', 'before_amended_engine', 'lemma', 'content', 'left',
               'right', 'claim_hypothesis', 'base_hypothesis', 'volume', 'pages', 'pages_read']
    buf = io.StringIO()
    w = csv.DictWriter(buf, columns, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(out)
    with open(os.path.join(OUT_DIR, 'scan_results_ee_600.tsv'), 'w', encoding='utf-8') as fh:
        fh.write(buf.getvalue())
    return out


def _tsv(rows):
    out = io.StringIO()
    w = csv.DictWriter(out, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--engine', default='T', choices=('T', 'M', 'D'),
                        help='T Tesseract (local), M Mistral (API), D DeepSeek (API); frozen')
    parser.add_argument('--after', choices=('T', 'M', 'D'),
                        help='only what this engine left pending')
    parser.add_argument('--reader-600', action='store_true',
                        help='amendment of 2026-11-14: T at 600 dpi; M, then F, where T is pending')
    parser.add_argument('--only-t', action='store_true', help='with --reader-600: T alone')
    parser.add_argument('--amend', action='store_true',
                        help='the published results under the amended rule (frozen OCR)')
    args = parser.parse_args(argv)
    if args.reader_600:
        from collections import Counter
        rows = rerun_600(('T',) if args.only_t else ('T', 'M', 'F'))
        print(Counter((r.get('engine', ''), r['verdict'], r['amended_verdict']) for r in rows).most_common())
        return 0
    if args.amend:
        from collections import Counter
        rows = amend()
        print(Counter((r['verdict'], r['engine'], r['amended']) for r in rows).most_common())
        return 0
    if args.engine == 'D' and not args.after:
        parser.error('D needs --after: it reads the gap of a row already placed')
    results = []
    if args.after:
        with open(os.path.join(OUT_DIR, f'scan_results_ee_{args.after}.tsv'), encoding='utf-8') as fh:
            prev = list(csv.DictReader(fh, delimiter='\t'))
        copy = {r['key']: r for r in eligible_rows()}
    else:
        prev, copy = eligible_rows(), None
    for k, r in enumerate(prev, 1):
        if copy is not None and r['verdict'] != PENDING:
            results.append(r)
            continue
        if args.engine == 'D':
            results.append(check_d(r))
        else:
            results.append(check(copy[r['key']] if copy is not None else r, args.engine))
        print(f'{k}/{len(prev)} {r["key"]} {results[-1]["verdict"]}', flush=True)
    name = f'scan_results_ee_{args.engine}.tsv'
    with open(os.path.join(OUT_DIR, name), 'w', encoding='utf-8') as fh:
        fh.write(_tsv(results))
    from collections import Counter
    print(name, Counter((r['verdict'], r.get('reason', '')) for r in results).most_common())
    return 0


if __name__ == '__main__':
    sys.exit(main())
