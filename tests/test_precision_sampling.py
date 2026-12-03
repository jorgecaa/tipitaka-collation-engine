"""Phase 1 of the precision study: the draw is reproducible from the C0 frame."""
import csv
import json
import os
import subprocess

import pytest

from foureditions.research.precision import sampling


def _git_has_c0():
    return subprocess.run(['git', '-C', sampling.workspace_root(), 'cat-file', '-e',
                           sampling.C0], capture_output=True).returncode == 0


pytestmark = pytest.mark.skipif(not _git_has_c0(), reason='commit C0 not available')


def test_the_versioned_files_regenerate_byte_for_byte():
    for name, text in sampling.build().items():
        with open(os.path.join(sampling.OUT_DIR, name), encoding='utf-8') as fh:
            assert fh.read() == text, name


def test_fifty_per_stratum_unique_keys_and_no_mahasangiti():
    with open(os.path.join(sampling.OUT_DIR, 'sample.tsv'), encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh, delimiter='\t'))
    assert len(rows) == 300 and len({r['key'] for r in rows}) == 300
    for stratum in sampling.STRATA:
        ranks = sorted(int(r['rank']) for r in rows if r['stratum'] == stratum)
        assert ranks == list(range(1, 51)), stratum
    assert {r['witness'] for r in rows} <= {'Ce', 'Ee', 'Se'}
    assert [int(r['order']) for r in rows] == list(range(1, 301))


def test_the_frame_counts_add_up():
    with open(os.path.join(sampling.OUT_DIR, 'frame.json'), encoding='utf-8') as fh:
        frame = json.load(fh)
    assert sum(frame['strata'].values()) == frame['claims_in_frame']
    assert frame['claims_in_frame'] + frame['excluded']['Mahāsaṅgīti'] == frame['claims_in_file']


def test_the_draw_does_not_depend_on_the_row_order_of_the_frame():
    header = 'Unidad\tNº de nota\tEdición\tClase de afirmación\tConcordancia de las rutas\n'
    lines = [f'U {i}\t{i}\tPTS\tlectura\ttriple\n' for i in range(60)]
    rows_a, _ = sampling.read_frame((header + ''.join(lines)).encode())
    rows_b, _ = sampling.read_frame((header + ''.join(reversed(lines))).encode())
    rank = lambda rows: [r['key'] for r in sorted(rows, key=lambda r: sampling.digest(
        sampling.SAMPLE_SEED, r['key']))][:50]
    assert rank(rows_a) == rank(rows_b)
