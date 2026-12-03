"""Phase 3 of docs/planes/PLAN-precision-afirmaciones.md: claims against the digital copy.

For each sampled claim (research/precision/sample.tsv, or the pilot drawn from
the reserve) this reads, from the published XML:

- the note (`xml_notes.population_of`: clause, class, complete reading from
  `<rdg reading>`, page references);
- the lemma (the whole one in the note's `<app lemma>`, located in the text
  just before the note) and two base words on each side, from the XML text
  with every note and tag removed;

and, from our copy of the witness, the cited page with the whole previous and
next page (`xml_notes.page`, the source modules' normalised text).  Then the
matching rule of phase 2 (`matching.verdict`) says match / no match / no
unique site.

What this shares with the filter: the source modules, the common notation and
the choice of which PTS volume or BJT file a page reference names
(`xml_notes.page`).  It shares no decision of the collation or of the
verification: it does not import `verify`, `collate`, `colony`, `expansion`
or `tex` (tests/test_precision_copy_check.py checks the source).

    python -m foureditions.research.precision.copy_check --pilot
    python -m foureditions.research.precision.copy_check
    python -m foureditions.research.precision.copy_check --by-address

**By address** (phase D of docs/planes/PLAN-direccion-por-palabra.md,
2026-11-13; matching.md §8): instead of searching the window for the
context, the claim is read at the word address the XML writes for it
(`<rdg at>`), in the witness's sheet as the source module delivers it
(`sources/raw_map.sheet`, the same sheet words the collation numbered), and
its letters are compared with the claim's content (`matching.verdict_at`).
The address comes from the collation; this mode therefore no longer
measures whether the site can be found without it.
"""
import argparse
import csv
import hashlib
import html
import io
import os
import re
import sys

from foureditions.alignment import pali_norm
from foureditions.apparatus import xml_notes
from foureditions.research.precision import matching, sampling

OUT_DIR = sampling.OUT_DIR
PILOT_SIZE = 10
CONTEXT_WORDS = 2
CATEGORY = {'lectura': matching.READING, 'adición (inserts X)': matching.ADDITION,
            'omisión': matching.OMISSION}
COLUMNS = ['key', 'stratum', 'witness', 'verdict', 'reason', 'lemma', 'content',
           'left', 'right', 'claim_hypothesis', 'base_hypothesis', 'window',
           'window_sha256']
ADDRESS_COLUMNS = ['key', 'stratum', 'witness', 'verdict', 'reason', 'lemma', 'content',
                   'at', 'at_check', 'words_at', 'raw']
_AT = re.compile(r'^(.+?)#(\d+)(?:-(\d+))?(?:\.\.(.+?)#(\d+))?$')

_SIGLA = re.compile(r'^((?:(?:[BCES]ᵉ|Kᵉ|Mᵉ|Ms|[BC][¹²])(?: ᵛ·ˡ·)?\s+)+)')


# ─────────────────────────────────────────────── the claims to check
def _read_tsv(path):
    with open(path, encoding='utf-8') as fh:
        return list(csv.DictReader(fh, delimiter='\t'))


def pilot_rows():
    """The pilot: the first PILOT_SIZE reserve claims by the order seed
    (the same rule that orders the sample; drawn from the reserve, not the sample)."""
    reserve = _read_tsv(os.path.join(OUT_DIR, 'reserve.tsv'))
    reserve.sort(key=lambda r: sampling.digest(sampling.ORDER_SEED, r['key']))
    return reserve[:PILOT_SIZE]


def sample_rows():
    return _read_tsv(os.path.join(OUT_DIR, 'sample.tsv'))


# ─────────────────────────────────────────────── the XML, as plain text
def _plain(raw: str):
    """The XML text without notes or tags, and for each raw offset its plain offset."""
    keep = []                   # (raw_start, raw_end) of kept text
    pos = 0
    for m in re.finditer(r'<note\b[^>]*>.*?</note>|<[^>]+>', raw, re.S):
        keep.append((pos, m.start()))
        pos = m.end()
    keep.append((pos, len(raw)))
    parts, starts = [], []
    total = 0
    for a, b in keep:
        starts.append((a, b, total))
        parts.append(html.unescape(raw[a:b]) if '&' in raw[a:b] else raw[a:b])
        total += len(parts[-1])
    return ''.join(parts), starts


def _to_plain(starts, offset):
    """Plain offset of raw `offset` (an offset inside removed markup maps to
    the plain text right after it)."""
    for a, b, p in starts:
        if offset <= b:
            return p + max(0, offset - a)
    return starts[-1][2]


def _letter_words(text):
    """Base text as the VRI module delivers it (`pali_norm`, common notation),
    split into whitespace words that keep some Pāli letters (paragraph
    numbers go)."""
    return [w for w in pali_norm.normalize(text, 'vri', fold_case=False).split()
            if matching.letters(w)]


_FILES: dict = {}


def _file(name):
    if name not in _FILES:
        with open(os.path.join(xml_notes.XML, name + '.mul.xml'), encoding='utf-16') as fh:
            raw = fh.read()
        _FILES[name] = (raw, xml_notes.population_of(name + '.mul.xml', raw), *_plain(raw))
    return _FILES[name]


_INDEX: dict = {}


def _claim(unit, note, witness):
    if not _INDEX:
        for name in xml_notes.archivos():
            for c in _file(name[:-len('.mul.xml')])[1]:
                _INDEX.setdefault((c['unidad'], c['nota'], c['edicion']), []).append(c)
    found = [c for c in _INDEX.get((unit, int(note), witness), []) if not c['aparato']]
    return found


def _app_lemma(c):
    """The whole lemma the note's `<app lemma="…">` carries (comparison form)."""
    raw = _file(c['archivo'])[0]
    m = re.search(r'<app [^>]*\blemma="([^"]*)"', raw[c['_ini']:c['_fin']])
    return html.unescape(m.group(1)) if m else None


def site(c):
    """(lemma, left words, right words) of a claim, from the XML text.

    The lemma is the one `<app lemma>` gives (all its words); it is located in
    the text by walking back from the note, word by word, until the words'
    letters equal the lemma's.  If they never do, the lemma is not located
    (empty).  `<seg>` is not needed: the note always stands after the lemma's
    last word."""
    raw, _, plain, starts = _file(c['archivo'])
    end = _to_plain(starts, c.get('_site', c['_ini']))
    lemma = _app_lemma(c)
    before = _letter_words(plain[max(0, end - 20000):end])
    right = _letter_words(plain[end:end + 2000])[:CONTEXT_WORDS]
    if lemma is None or 'dentro' in c:
        return '', [], right
    want = matching.letters(lemma)
    acc, k = '', 0
    while k < len(before) and len(acc) < len(want):
        k += 1
        acc = matching.letters(' '.join(before[-k:]))
    if acc != want:
        return '', [], right
    return ' '.join(before[-k:]), before[:-k][-CONTEXT_WORDS:], right


def content(c, category):
    """(content, problem): the reading, the added text, or '' for an omission."""
    clause = _SIGLA.sub('', c['clausula']).strip()
    if '°' in clause or 'dentro' in c:
        return None, 'subsegment'
    if category == matching.OMISSION:
        return '', ''
    if category == matching.ADDITION:
        m = re.match(r'inserts?\s+(.*)$', clause)
        return (m.group(1).strip(), '') if m else (None, 'addition not parsed')
    if c.get('lectura'):
        return c['lectura'], ''
    if clause.startswith('-') or clause.endswith('-'):
        return None, 'incomplete reading'
    return clause, ''


# ─────────────────────────────────────────────── the witness's window
def window(c):
    """(citation, text) of the cited page with the whole previous and next."""
    saved = xml_notes.NEIGHBORING
    xml_notes.NEIGHBORING = 10 ** 9           # whole neighbouring pages
    try:
        p = xml_notes.page(c)
    finally:
        xml_notes.NEIGHBORING = saved
    if p.get('falta'):
        return p.get('cita', ''), ''
    text = ' '.join(x for x in (p.get('anterior'), p.get('texto'), p.get('siguiente')) if x)
    return p.get('cita', ''), text


# ─────────────────────────────────────────────── one claim
def check(row):
    found = _claim(row['unit'], row['note'], row['witness'])
    out = {'key': row['key'], 'stratum': row['stratum'], 'witness': row['witness']}
    if len(found) != 1:
        out.update(verdict=matching.NO_SITE,
                   reason='claim not found in XML' if not found else 'claim found twice')
        return out
    c = found[0]
    category = CATEGORY[c['clase']]
    if category != row['claim_class']:
        out.update(verdict=matching.NO_SITE, reason='class differs from the frame')
        return out
    lemma, left, right = site(c)
    con, problem = content(c, category)
    cita, text = window(c)
    out.update(lemma=lemma, content=con or '', left=' '.join(left), right=' '.join(right),
               window=cita, window_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest())
    if problem:
        out.update(verdict=matching.NO_SITE, reason=problem)
        return out
    if not lemma:
        out.update(verdict=matching.NO_SITE, reason='lemma not found')
        return out
    v, reason, ch, bh = matching.verdict(category, ' '.join(left), lemma, con,
                                         ' '.join(right), text)
    out.update(verdict=v, reason=reason, claim_hypothesis=ch, base_hypothesis=bh)
    return out


def words_at(sig, at):
    """The witness's sheet words at `at` (`ref#o`, `ref#o1-o2`,
    `ref1#o1..ref2#o2`, 1-based), or None if the address cannot be read."""
    from foureditions.sources import raw_map
    m = _AT.match(at or '')
    if not m:
        return None
    r1, o1, o2, r2, o3 = m.groups()
    parts = [(r1, int(o1), int(o2 or o1))] if not r2 else \
        [(r1, int(o1), None), (r2, 1, int(o3))]
    out = []
    for ref, a, b in parts:
        got = raw_map.sheet(sig, ref)
        if got is None:
            return None
        words = got[0]
        b = len(words) if b is None else b
        if not 1 <= a <= b <= len(words):
            return None
        out.extend(words[a - 1:b])
    return out


def check_at(row):
    """One claim, read at its word address (matching.md §8)."""
    found = _claim(row['unit'], row['note'], row['witness'])
    out = {'key': row['key'], 'stratum': row['stratum'], 'witness': row['witness']}
    if len(found) != 1:
        out.update(verdict=matching.NO_SITE,
                   reason='claim not found in XML' if not found else 'claim found twice')
        return out
    c = found[0]
    category = CATEGORY[c['clase']]
    lemma, _, _ = site(c)
    con, problem = content(c, category)
    d = c.get('direccion') or {}
    out.update(lemma=lemma, at=d.get('at', ''), at_check=d.get('at-check', ''),
               raw=d.get('raw', ''))
    if not problem and lemma and matching.notation_only(category, lemma, con):
        out.update(content=con or '', verdict=matching.CONVENTION, reason='notation only')
        return out
    if category == matching.ADDITION and not problem:
        # the address covers the `<rdg reading>`: the anchor word plus the addition
        raw = _file(c['archivo'])[0]
        m = re.search(r'<rdg wit="' + re.escape(row['witness']) + r'" reading="([^"]*)"',
                      raw[c['_ini']:c['_fin']])
        con = html.unescape(m.group(1)) if m else None
        problem = '' if m else 'addition reading not found'
        lemma = lemma.split()[-1] if lemma else lemma
    out['content'] = con or ''
    if problem:
        out.update(verdict=matching.NO_SITE, reason=problem)
        return out
    if not lemma:
        out.update(verdict=matching.NO_SITE, reason='lemma not found')
        return out
    if category != matching.OMISSION and not d.get('at'):
        if not matching.notation_only(category, lemma, con):
            out.update(verdict=matching.NO_ADDRESS, reason='no address written')
            return out
    ws = words_at(row['witness'], d.get('at')) if d.get('at') else None
    out['words_at'] = ' '.join(ws or [])
    v, reason = matching.verdict_at(category, lemma, con, ws)
    out.update(verdict=v, reason=reason)
    return out


def run(rows, by_address=False):
    return [(check_at if by_address else check)(r) for r in rows]


def _tsv(rows, columns=COLUMNS):
    out = io.StringIO()
    w = csv.DictWriter(out, columns, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--pilot', action='store_true', help='the pilot from the reserve')
    parser.add_argument('--by-address', action='store_true',
                        help='read each claim at its word address (matching.md §8)')
    args = parser.parse_args(argv)
    rows = pilot_rows() if args.pilot else sample_rows()
    results = run(rows, args.by_address)
    name = ('pilot_results' if args.pilot else 'copy_results') + \
        ('_by_address.tsv' if args.by_address else '.tsv')
    with open(os.path.join(OUT_DIR, name), 'w', encoding='utf-8') as fh:
        fh.write(_tsv(results, ADDRESS_COLUMNS if args.by_address else COLUMNS))
    from collections import Counter
    print(name, Counter((r['verdict'], r.get('reason', '')) for r in results).most_common())
    return 0


if __name__ == '__main__':
    sys.exit(main())
