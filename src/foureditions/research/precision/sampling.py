"""Phase 1 of docs/planes/PLAN-precision-afirmaciones.md: frame, draw, pre-registration.

The frame is `CONCORDANCIA.tsv` as frozen in commit C0, read through git so the
draw does not depend on whatever the working tree holds later.  A claim is one
row (unit, note number, witness).  Mahāsaṅgīti rows are outside the frame.

Draw: for each claim, r = SHA-256(seed + "|" + key) with key = unit|note|witness;
within each of the six strata (class x concordance) claims are sorted by r
ascending; the first 50 are the sample, the rest the reserve, in that order.
A second seed only fixes the order in which the 300 are presented.

    python -m foureditions.research.precision.sampling          # write the files
    python -m foureditions.research.precision.sampling --check  # compare only
"""
import argparse
import csv
import hashlib
import io
import json
import os
import subprocess
import sys

from foureditions.config.runtime import workspace_root

C0 = 'f4ffaaa5fd6027f0de120f536b5fb94d9f9512b5'
FRAME_FILE = 'outputs/tipitaka-collated/CONCORDANCIA.tsv'
C0_FILES = (
    'outputs/tipitaka-collated/CONCORDANCIA.tsv',
    'outputs/tipitaka-collated/REVISION-MANUAL.tsv',
    'outputs/tipitaka-collated/REVISION.md',
    'outputs/tipitaka-collated/HUELLA.json',
)
SAMPLE_SEED = 'foureditions-precision-2026-11-12-sample'
ORDER_SEED = 'foureditions-precision-2026-11-12-order'
PER_STRATUM = 50
RESERVE_PER_STRATUM = 100   # the whole reserve order follows from the seed

CLASSES = {'lectura': 'reading', 'adición (inserts X)': 'addition', 'omisión': 'omission'}
CONCORDANCES = {'triple': 'triple', 'doble': 'double'}
WITNESSES = {'cingalesa': 'Ce', 'PTS': 'Ee', 'tailandesa': 'Se'}
EXCLUDED_WITNESSES = {'Mahāsaṅgīti'}
STRATA = [f'{c}-{k}' for c in ('reading', 'addition', 'omission') for k in ('triple', 'double')]

OUT_DIR = os.path.join(workspace_root(), 'research', 'precision')
COLUMNS = ['order', 'stratum', 'rank', 'key', 'unit', 'note', 'witness',
           'claim_class', 'concordance', 'frame_row', 'hash']


def _git_bytes(path, commit=C0):
    return subprocess.run(['git', '-C', workspace_root(), 'show', f'{commit}:{path}'],
                          check=True, capture_output=True).stdout


def digest(seed, key):
    return hashlib.sha256(f'{seed}|{key}'.encode('utf-8')).hexdigest()


def read_frame(data=None):
    """Rows of the frame at C0, plus the count of rows left out and why."""
    data = _git_bytes(FRAME_FILE) if data is None else data
    reader = csv.reader(io.StringIO(data.decode('utf-8')), delimiter='\t')
    header = next(reader)
    assert header == ['Unidad', 'Nº de nota', 'Edición', 'Clase de afirmación',
                      'Concordancia de las rutas'], header
    rows, excluded, seen = [], {}, set()
    for number, (unit, note, edition, cls, conc) in enumerate(reader, start=1):
        if edition in EXCLUDED_WITNESSES:
            excluded[edition] = excluded.get(edition, 0) + 1
            continue
        if edition not in WITNESSES or cls not in CLASSES or conc not in CONCORDANCES:
            raise ValueError(f'row {number}: unexpected values {edition!r} {cls!r} {conc!r}')
        key = f'{unit}|{note}|{WITNESSES[edition]}'
        if key in seen:
            raise ValueError(f'duplicated key {key!r}; the plan says to add the row ordinal')
        seen.add(key)
        rows.append({'key': key, 'unit': unit, 'note': note,
                     'witness': WITNESSES[edition], 'claim_class': CLASSES[cls],
                     'concordance': CONCORDANCES[conc],
                     'stratum': f'{CLASSES[cls]}-{CONCORDANCES[conc]}',
                     'frame_row': number})
    return rows, excluded


def draw(rows):
    """Sample (300 rows, in presentation order) and reserve (per stratum, in draw order)."""
    by_stratum = {s: [] for s in STRATA}
    for row in rows:
        by_stratum[row['stratum']].append(dict(row, hash=digest(SAMPLE_SEED, row['key'])))
    sample, reserve = [], []
    for stratum in STRATA:
        ranked = sorted(by_stratum[stratum], key=lambda r: r['hash'])
        if len(ranked) < PER_STRATUM:
            raise ValueError(f'stratum {stratum} has only {len(ranked)} claims')
        for rank, row in enumerate(ranked, start=1):
            row['rank'] = rank
        sample.extend(ranked[:PER_STRATUM])
        reserve.extend(ranked[PER_STRATUM:PER_STRATUM + RESERVE_PER_STRATUM])
    sample.sort(key=lambda r: digest(ORDER_SEED, r['key']))
    for order, row in enumerate(sample, start=1):
        row['order'] = order
    for row in reserve:
        row['order'] = ''
    return sample, reserve, {s: len(v) for s, v in by_stratum.items()}


def _tsv(rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, COLUMNS, delimiter='\t', lineterminator='\n',
                            extrasaction='ignore')
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def build():
    """Every output file of phase 1, as {name: text}."""
    rows, excluded = read_frame()
    sample, reserve, sizes = draw(rows)
    frame = {
        'c0_commit': C0,
        'frame_file': FRAME_FILE,
        'sha256_at_c0': {p: hashlib.sha256(_git_bytes(p)).hexdigest() for p in C0_FILES},
        'claims_in_file': len(rows) + sum(excluded.values()),
        'excluded': {'Mahāsaṅgīti': excluded.get('Mahāsaṅgīti', 0),
                     'reason': 'not among the witnesses of the study (Ce, Ee, Se); reversible'},
        'claims_in_frame': len(rows),
        'strata': sizes,
        'by_witness': {w: sum(1 for r in rows if r['witness'] == w) for w in ('Ce', 'Ee', 'Se')},
    }
    seeds = {
        'sample_seed': SAMPLE_SEED,
        'order_seed': ORDER_SEED,
        'rule': 'hash = SHA-256(seed + "|" + key), key = unit|note|witness (Ce/Ee/Se); '
                'ascending hash within stratum; first 50 = sample, the rest = reserve '
                'in that order; presentation order = ascending SHA-256(order_seed|key)',
        'per_stratum': PER_STRATUM,
        'reserve_written_per_stratum': RESERVE_PER_STRATUM,
        'fixed_in': 'docs/planes/PLAN-precision-afirmaciones.md, phase 1, before the draw',
    }
    dump = lambda d: json.dumps(d, ensure_ascii=False, indent=1) + '\n'
    return {'frame.json': dump(frame), 'seeds.json': dump(seeds),
            'sample.tsv': _tsv(sample), 'reserve.tsv': _tsv(reserve)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check', action='store_true',
                        help='compare with the versioned files instead of writing')
    args = parser.parse_args(argv)
    files = build()
    if args.check:
        bad = []
        for name, text in files.items():
            path = os.path.join(OUT_DIR, name)
            if not os.path.exists(path) or open(path, encoding='utf-8').read() != text:
                bad.append(name)
        print('identical' if not bad else 'differ: ' + ', '.join(bad))
        return 1 if bad else 0
    os.makedirs(OUT_DIR, exist_ok=True)
    for name, text in files.items():
        with open(os.path.join(OUT_DIR, name), 'w', encoding='utf-8') as fh:
            fh.write(text)
    frame = json.loads(files['frame.json'])
    print(f"frame {frame['claims_in_frame']} claims; strata {frame['strata']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
