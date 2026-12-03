"""The sample of the precision study, mapped by content onto the current XML.

The sample (research/precision/sample.tsv) keys each claim `unit|note|witness`
on the XML frozen in C0 (`sampling.C0`).  Every regeneration renumbers notes
inside a unit, so after one the same key may name another claim: rerunning
`copy_check` by note number then measures a different sample.  This maps each
sampled claim onto the current XML by what it says, not by its number:

- **signature**: unit, witness, class and visible clause of the note
  (`xml_notes.population_of`); the full reading is not used, because the C0
  XML has no `<app>`/`<rdg reading>` to read it from;
- **context**: the last CONTEXT_WORDS base words before the note, letters only
  (`copy_check._letter_words`, `matching.letters`), with every note and tag
  removed.

A current claim with the same signature and context is the sampled one.  If
several share both (twins), the claim's order among its C0 twins picks the
same-ranked current one, only when C0 and now have as many twins (else which
twin left is unknown: `ambiguous`).  Otherwise the claim is
reported, never guessed: `removed from XML` (no current claim with that
signature) or `content found, context differs`.

    python -m foureditions.research.precision.remap            # map, then copy_check both modes

Writes `sample_remapped.tsv` (the sample with the current `key`/`note`,
`c0_note` and `remap`), `copy_results_remapped.tsv` and
`copy_results_remapped_by_address.tsv`.  The frozen results of C0
(`copy_results*.tsv`) are not touched.
"""
import argparse
import collections
import csv
import io
import os
import sys

from foureditions.apparatus import xml_notes
from foureditions.research.precision import copy_check as cc, matching, sampling

OUT_DIR = sampling.OUT_DIR
CONTEXT_WORDS = 5
CONTEXT_REACH = 3000          # plain characters looked back for the context
C0_XML = 'outputs/tipitaka-collated/{}.mul.xml'
SAMPLE_OUT = 'sample_remapped.tsv'
COPY_OUT = 'copy_results_remapped.tsv'
ADDRESS_OUT = 'copy_results_remapped_by_address.tsv'

CONTENT = 'content+context'
BY_ORDER = 'content+context, by order'
AMBIGUOUS = 'ambiguous'
REMOVED = 'removed from XML'
CONTEXT_DIFFERS = 'content found, context differs'
RENUMBERED = ' (renumbered)'


# ─────────────────────────────────────────────── claims of one XML file
class Claim(collections.namedtuple('Claim', 'signature note offset plain starts')):
    """One claim: its signature, its note number and where to read its context."""

    def context(self):
        end = cc._to_plain(self.starts, self.offset)
        words = cc._letter_words(self.plain[max(0, end - CONTEXT_REACH):end])
        return tuple(matching.letters(w) for w in words[-CONTEXT_WORDS:])


def claims_of(raw, name, units):
    """The claims of the units `units` in one XML file, by unit, in file order."""
    plain, starts = cc._plain(raw)
    out = collections.defaultdict(list)
    for c in xml_notes.population_of(name + '.mul.xml', raw):
        if c['aparato'] or c['unidad'] not in units:
            continue
        sig = (c['unidad'], c['edicion'], c['clase'], c['clausula'])
        out[c['unidad']].append(Claim(sig, c['nota'], c['_ini'], plain, starts))
    return out


# ─────────────────────────────────────────────── the matching rule
def match(old_claims, new_claims, note, witness):
    """Map C0 note `note` of `witness` onto `new_claims` (both: one unit's claims).

    Returns (current note or None, label).  Each argument is a list of objects
    with `signature`, `note` and `context()`."""
    own = [x for x in old_claims if x.note == note and x.signature[1] == witness]
    if len(own) != 1:
        return None, f'C0 claim found {len(own)} times'
    sig, ctx = own[0].signature, own[0].context()
    candidates = [x for x in new_claims if x.signature == sig]
    exact = [x for x in candidates if x.context() == ctx]
    old_exact = [x.note for x in old_claims if x.signature == sig and x.context() == ctx]
    if len(exact) == 1 and len(old_exact) == 1:
        pick, label = exact[0], CONTENT
    elif exact:
        if len(exact) != len(old_exact):        # which twin went is unknown
            return None, AMBIGUOUS
        pick, label = exact[old_exact.index(note)], BY_ORDER
    else:
        return None, CONTEXT_DIFFERS if candidates else REMOVED
    return pick.note, label + ('' if pick.note == note else RENUMBERED)


# ─────────────────────────────────────────────── the sample
def _unit_files():
    cc._claim('', 0, '')                       # builds the current index
    out = {}
    for (unit, _note, _wit), cs in cc._INDEX.items():
        out.setdefault(unit, cs[0]['archivo'])
    return out


def remap(sample):
    """The sample rows with `key`/`note` of the current XML, `c0_note` and `remap`."""
    units = {r['unit'] for r in sample}
    unit_file = _unit_files()
    old_cache, new_cache = {}, {}

    def old(name):
        if name not in old_cache:
            raw = sampling._git_bytes(C0_XML.format(name)).decode('utf-16')
            old_cache[name] = claims_of(raw, name, units)
        return old_cache[name]

    def new(name):
        if name not in new_cache:
            new_cache[name] = claims_of(cc._file(name)[0], name, units)
        return new_cache[name]

    rows = []
    for r in sample:
        row = dict(r, c0_note=r['note'], remap='')
        name = unit_file.get(r['unit'])
        if not name:
            row['remap'] = 'unit not in current XML'
        else:
            u = r['unit']
            note, label = match(old(name).get(u, []), new(name).get(u, []),
                                int(r['note']), r['witness'])
            row['remap'] = label
            if note is not None:
                row['note'] = str(note)
                row['key'] = f"{u}|{note}|{r['witness']}"
        rows.append(row)
    return rows


def matched(rows):
    return [r for r in rows if r['remap'].startswith(CONTENT)]


def _tsv(rows, columns):
    out = io.StringIO()
    w = csv.DictWriter(out, columns, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(rows)
    return out.getvalue()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    sample = cc.sample_rows()
    rows = remap(sample)
    columns = list(sample[0].keys()) + ['c0_note', 'remap']
    with open(os.path.join(OUT_DIR, SAMPLE_OUT), 'w', encoding='utf-8') as fh:
        fh.write(_tsv(rows, columns))
    print(SAMPLE_OUT, collections.Counter(r['remap'] for r in rows).most_common())
    keep = matched(rows)
    for name, by_address, cols in ((COPY_OUT, False, cc.COLUMNS),
                                   (ADDRESS_OUT, True, cc.ADDRESS_COLUMNS)):
        results = cc.run(keep, by_address)
        with open(os.path.join(OUT_DIR, name), 'w', encoding='utf-8') as fh:
            fh.write(cc._tsv(results, cols))
        print(name, collections.Counter((x['verdict'], x.get('reason', ''))
                                        for x in results).most_common())
    return 0


if __name__ == '__main__':
    sys.exit(main())
