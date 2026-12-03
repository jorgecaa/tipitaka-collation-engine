"""Dated amendment (2026-11-14) to the by-address mode of phase 3 of
docs/planes/PLAN-precision-afirmaciones.md: the claims left with no address.

An omission carries no word address (the witness prints nothing there), and
5 additions of the sample were written without one, so the by-address mode
left them all pending (`copy_results_by_address.tsv`: 105 of 300).  Here
each of those claims is read in the **bracket** its neighbours give: the
witness's sheet words between the nearest claim before and the nearest
after, in the same unit and of the same witness, that do carry an address
(`defect_scope.bracket`).  The site has to lie there.  The rule is phase 2's
(`matching.verdict`: the claim's hypothesis once and the base's never →
match; the reverse → no match; otherwise pending, with its reason), with
the bracket as the window instead of the cited page and its neighbours.

What this shares with the collation: the neighbours' addresses come from it,
as in the by-address mode; it does not measure whether the site can be found
without the collation.

Guard: the sheets are read today, the addresses were written by the study's
XML (`dossier.STUDY_XML`).  A neighbour whose `raw` token no longer stands
at its address in today's sheet means the sheet changed since; the claim is
then left pending (`sheet changed`), never read in a shifted bracket.

Nothing is replaced: `copy_results_by_address.tsv` stays as it was; this
writes `copy_results_by_address_bracket.tsv`, every row of the by-address
results with the bracketed ones re-judged.

    python -m foureditions.research.precision.bracket_check
"""
import argparse
import collections
import csv
import io
import os
import subprocess
import sys
import tempfile

from foureditions.apparatus import xml_notes
from foureditions.config.runtime import workspace_root
from foureditions.research.precision import copy_check as cc, defect_scope as ds, matching

OUT_DIR = cc.OUT_DIR
SOURCE = os.path.join(OUT_DIR, 'copy_results_by_address.tsv')
OUT = os.path.join(OUT_DIR, 'copy_results_by_address_bracket.tsv')
DATE = '2026-11-14'
COLUMNS = cc.ADDRESS_COLUMNS + ['amended', 'bracket']
SHEET_CHANGED = 'sheet changed since the study XML'
NO_BRACKET = 'no bracket'


def needs_bracket(row) -> bool:
    """The by-address rows this amendment re-judges: pending for lack of an address."""
    return row['verdict'] == matching.NO_ADDRESS


def neighbour_holds(c, claims, k, step) -> bool:
    """The nearest addressed claim of the same witness and unit on that side
    still finds its `raw` token at its address in today's sheet (or has no
    `raw` to check)."""
    from foureditions.sources import raw_map
    j = k + step
    while 0 <= j < len(claims) and claims[j]['unidad'] == c['unidad']:
        x = claims[j]
        d = x.get('direccion') or {}
        if x['edicion'] == c['edicion'] and not x['aparato'] and d.get('at'):
            if not d.get('raw'):
                return True
            ends = ds._ends(d['at'])
            got = raw_map.raw_span(c['edicion'], *ends) if ends else None
            return got is not None and matching.letters(got) == matching.letters(d['raw'])
        j += step
    return True


def judge(c, claims, k):
    """(verdict, reason, bracket text) of one claim in its bracket."""
    category = cc.CATEGORY[c['clase']]
    lemma, left, right = cc.site(c)
    con, problem = cc.content(c, category)
    if problem:
        return matching.NO_SITE, problem, ''
    if not lemma:
        return matching.NO_SITE, 'lemma not found', ''
    if not (neighbour_holds(c, claims, k, -1) and neighbour_holds(c, claims, k, +1)):
        return matching.NO_SITE, SHEET_CHANGED, ''
    words = ds.bracket(c, claims, k)
    if words is None:
        return matching.NO_SITE, NO_BRACKET, ''
    text = ' '.join(words)
    v, reason, _, _ = matching.verdict(category, ' '.join(left), lemma, con or '',
                                       ' '.join(right), text)
    return v, reason, text


def study_xml(commit):
    """A folder holding the study XML (`outputs/tipitaka-collated` at `commit`)."""
    tmp = tempfile.mkdtemp(prefix='precision-xml-')
    root = workspace_root()
    arch = subprocess.run(['git', '-C', root, 'archive', commit, 'outputs/tipitaka-collated'],
                          check=True, capture_output=True).stdout
    subprocess.run(['tar', '-x', '-C', tmp], input=arch, check=True)
    return os.path.join(tmp, 'outputs', 'tipitaka-collated')


def run(rows):
    out = []
    for r in rows:
        row = dict(r, amended='', bracket='')
        if needs_bracket(r):
            found = cc._claim(r['key'].split('|')[0], r['key'].split('|')[1], r['witness'])
            if len(found) != 1:
                row.update(verdict=matching.NO_SITE, reason='claim not found in XML',
                           amended=DATE)
            else:
                c = found[0]
                claims = cc._file(c['archivo'])[1]
                k = next(i for i, x in enumerate(claims) if x is c)
                v, reason, text = judge(c, claims, k)
                row.update(verdict=v, reason=reason, bracket=text[:600], amended=DATE)
        out.append(row)
    return out


def main(argv=None):
    from foureditions.research.precision import dossier
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    xml_notes.XML = study_xml(dossier.STUDY_XML)
    with open(SOURCE, encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh, delimiter='\t'))
    results = run(rows)
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(results)
    with open(OUT, 'w', encoding='utf-8') as fh:
        fh.write(buf.getvalue())
    print(os.path.basename(OUT), collections.Counter(
        (x['stratum'].split('-')[0], x['verdict'], x['reason'])
        for x in results if x['amended']).most_common())
    return 0


if __name__ == '__main__':
    sys.exit(main())
