"""Whether a note of the Paṭṭhāna is demonstrated at its place, and the sample for Jorge
(docs/PLAN-patthana.md, phase 5)."""
import json
import os

import pytest

from foureditions.alignment import patthana_align as pa
from foureditions.research.precision import measure_patthana_bench as bench
from foureditions.research.precision import measure_patthana_truth as truth
from foureditions.research.precision import sample_patthana as sample
from foureditions.research.precision.measure_pts_start import OUT_DIR
from foureditions.verification import patthana_verify as pv

ANSWER = '{0} dhammo {0}ssa dhammassa {1}paccayena paccayo {0}ā khandhā {2} khandhānaṃ {1}paccayena paccayo '
TEXT = ''.join(ANSWER.format(k, c, 'sampayuttakānaṃ') for c in ('hetu', 'ārammaṇa', 'adhipati') for k in ('kusala', 'akusala'))


def place(other, edition='ms'):
    base = TEXT.split()
    return pv.Place(base, other.split(), edition), pa.collate(base, other.split(), edition, pa._engine().SIGLUM[edition]).notes


def changed(old, new, nth):
    """The text with its nth `old` changed."""
    parts = TEXT.split(old)
    return old.join(parts[:nth + 1]) + new + old.join(parts[nth + 1:])


@pytest.mark.parametrize('new', ['sampayuttānaṃ', 'sampayuttakānaṃ vipākānaṃ', ''])
@pytest.mark.parametrize('nth', [0, 2, 5])
def test_a_note_is_demonstrated_where_it_is_and_not_at_its_twin(new, nth):
    where, notes = place(changed('sampayuttakānaṃ', new, nth))
    assert len(notes) == 1
    n = notes[0]
    assert pv.level(where.routes(n), n.silence) >= pv.NEEDED
    spots = [i for i, w in enumerate(where.b.text) if w == 'sampayuttakānaṃ']
    assert spots[nth] == n.first
    for i in spots:
        if i != n.first:
            moved = n._replace(first=i, end=i + n.end - n.first)
            assert pv.level(where.routes(moved), n.silence) < pv.NEEDED


def test_an_abbreviation_needs_the_order():
    assert pv.level(('letras', 'sitio'), 'abbr.') < pv.NEEDED <= pv.level(('letras', 'orden'), 'abbr.')
    assert pv.level(('letras', 'sitio'), '') >= pv.NEEDED


def test_a_passage_the_base_abbreviates_has_no_route():
    where, notes = place(changed('sampayuttakānaṃ', 'sampayuttānaṃ', 0))
    assert where.routes(notes[0]._replace(complete=True)) == ()


def test_the_letters_on_both_sides_count_only_with_the_order():
    """`vecinas`, in the Paṭṭhāna: a formula has twins, with the same letters around."""
    base, other = TEXT.split(), changed('sampayuttakānaṃ', 'sampayuttānaṃ', 2).split()
    n, = pa.collate(base, other, 'ms', 'Ms').notes
    where = pv.Place(base, other, 'ms', near=True)
    assert {'orden', 'vecinas'} <= set(where.routes(n))
    assert where.routes(n._replace(complete=True)) == ('orden', 'vecinas')
    for i, w in enumerate(where.b.text):
        if w == 'sampayuttakānaṃ' and i != n.first:
            assert pv.level(where.routes(n._replace(first=i, end=i + 1)), '') < pv.NEEDED


def test_a_neighbour_that_varies_too_is_compared_as_its_note_says():
    base = TEXT.split()
    k = [i for i, w in enumerate(base) if w == 'sampayuttakānaṃ'][1]
    other = [*base[:k], 'sampayuttānaṃ', 'khandhassa', *base[k + 2:]]
    got = pa.collate(base, other, 'ms', 'Ms').notes
    where = pv.Place(base, other, 'ms', near=True)
    n = next(x for x in got if x.first <= k < x.end)
    claim = (n.first, n.end, n.reading, n.silence, n.start, n.stop)
    assert not where.told(*claim)
    where.know(got)
    assert where.told(*claim)


def test_the_table_is_a_proposal_that_nothing_reads_but_its_measure():
    with open(os.path.join(OUT_DIR, truth.TABLE), encoding='utf-8') as fh:
        assert json.load(fh)['qué es'].startswith('PROPUESTA')
    src = os.path.dirname(os.path.dirname(os.path.dirname(truth.__file__)))
    for folder, _, names in os.walk(src):
        for name in names:
            if name.endswith('.py') and name != 'measure_patthana_truth.py':
                with open(os.path.join(folder, name), encoding='utf-8') as fh:
                    assert truth.TABLE not in fh.read(), name


def test_a_cell_with_few_cases_falls_back_to_a_wider_one():
    t = {'media': 0.9, 'celdas': {'lectura|x|2': (5, 0), 'lectura||2': (40, 40), 'lectura||': (99, 50)}}
    assert truth.score(t, 'lectura', 'x', 2) == (40 + truth.SMOOTHED * 0.9) / (40 + truth.SMOOTHED)
    assert truth.score(t, 'in full', '', 0) == 0


def test_stretches_cut_no_change():
    book = bench.books('abierto')[0]
    words, changes = book['base'].split(), book['changes']['Se']
    got = truth.stretches(words, changes)
    assert got[0][0] == 0 and got[-1][1] == len(words) and all(x[1] == y[0] for x, y in zip(got, got[1:]))
    assert [c for *_, own in got for c in own] == changes
    assert all(a <= c['a'] and c['b'] <= z for a, z, own in got for c in own)


# ─────────────────────────────────────────────── the sample
@pytest.fixture(scope='module')
def key():
    with open(os.path.join(sample.FOLDER, f'clave-patthana-{sample.DATE}.json'), encoding='utf-8') as fh:
        return json.load(fh)


@pytest.mark.parametrize('edition', sample.NAMES)
def test_the_sheet_has_forty_cases_and_does_not_tell_the_group(key, edition):
    cases = key['casos'][edition]
    assert len(cases) == 40 and all([c['grupo'] for c in cases].count(g) == n for g, n in sample.GROUPS.items())
    with open(os.path.join(sample.FOLDER, f'patthana-{edition}-{sample.DATE}.md'), encoding='utf-8') as fh:
        sheet = fh.read()
    assert sheet.count('\nRespuesta: ') == sheet.count('\n### ') == 40
    assert not any(x in sheet for x in ('demostrad', 'sin demostrar', *pv.ROUTES[:2]))
