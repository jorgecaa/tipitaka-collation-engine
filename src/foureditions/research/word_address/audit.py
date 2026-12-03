"""Audit phase-A mismatches without rerunning or changing the collation.

Nearby matches are diagnostic evidence only, never corrected addresses.
Prefixes are compared separately because nasal folding depends on word boundaries.
"""
import collections
import csv
import json
import unicodedata
from pathlib import Path

from . import measure as m
from foureditions.research.precision.matching import letters, PALI_LETTERS


def prefix_lengths(words, start, reading, limit):
    wanted = letters(reading)
    if not wanted or start < 0 or start >= len(words):
        return []
    return [n for n in range(1, min(limit, len(words) - start) + 1)
            if letters(' '.join(words[start:start + n])) == wanted]


def literal_letters(text):
    return ''.join(c for c in unicodedata.normalize('NFC', text).lower()
                   if c in PALI_LETTERS).replace('ṁ', 'ṃ')


def main():
    root = Path(m.OUT_DIR)
    with (root / 'addresses.tsv').open() as fh:
        rows = list(csv.DictReader(fh, delimiter='\t'))
    counts = collections.Counter((r['witness'], r['kind'], r['result']) for r in rows)
    grouped = collections.defaultdict(list)
    for row in rows:
        if row['result'] == 'no match':
            grouped[row['unit']].append(row)
    output = []
    for uid, misses in grouped.items():
        units, i = m._units_and_index(uid)
        sheets = {}
        m.collate.texts(units, i, {}, sheets=sheets)
        pages = {ref: text.split() for e in ('pts', 'bjt', 'ms')
                 for ref, text in sheets.get(e, ())}
        successors = {}
        for edition in ('pts', 'bjt', 'ms'):
            refs = [ref for ref, _ in sheets.get(edition, ())]
            successors.update({ref: refs[k + 1:k + 7] for k, ref in enumerate(refs)})
        for row in misses:
            ref, _, ordinal = row['address'].rpartition('#')
            start = int(ordinal.split('-')[0]) - 1
            words = pages[ref]
            limit = len(row['reading'].split()) + 6
            at = prefix_lengths(words, start, row['reading'], limit)
            nearby = {str(d): prefix_lengths(words, start + d, row['reading'], limit)
                      for d in range(-5, 6) if d}
            nearby = {d: n for d, n in nearby.items() if n}
            continued = words + [w for next_ref in successors.get(ref, []) for w in pages[next_ref]]
            cross = [n for n in prefix_lengths(continued, start, row['reading'], limit)
                     if start + n > len(words)]
            literal = [n for n in range(1, min(limit, len(words) - start) + 1)
                       if literal_letters(' '.join(words[start:start+n])) == literal_letters(row['reading'])]
            output.append({**row, 'cross_boundary_lengths': json.dumps(cross),
                           'literal_lengths': json.dumps(literal), 'prefix_lengths_at_address': json.dumps(at),
                           'nearby_offsets': json.dumps(nearby),
                           'context': ' '.join(words[max(0, start - 5):start + limit + 5]),
                           'audit': 'prefix matches at address' if at else
                                    'crosses page or segment boundary' if cross else
                                    'word-boundary nasal folding' if literal else
                                    'nearby match only' if nearby else 'unresolved'})
    m._write('address_mismatch_audit.tsv', output)
    summary = {'counts': [{'witness': w, 'kind': k, 'result': r, 'count': n}
                         for (w, k, r), n in sorted(counts.items())],
               'audit': dict(collections.Counter(r['audit'] for r in output)),
               'by_unit_witness': {f'{u} / {w}': dict(collections.Counter(
                   r['audit'] for r in output if r['unit'] == u and r['witness'] == w))
                   for u, w in sorted({(r['unit'], r['witness']) for r in output})}}
    (root / 'address_audit_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2)+'\n')
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
