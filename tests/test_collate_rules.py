"""Rules of `alignment.collate` on minimal cases: the silences set aside, the absorbed reading
and the vowel junctions (audit of 2026-12-21)."""
from __future__ import annotations

import pytest

BEFORE = 'ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati jetavane '
AFTER = ' tatra kho bhikkhū āmantesi bhadante paccassosuṃ'


def _quiet(base: str, witness: str) -> tuple:
    from foureditions.alignment import collate as c
    quiet, report = {}, {}
    c.variantes({'vri': BEFORE + base + AFTER, 'se': BEFORE + witness + AFTER}, report,
                agree={}, quiet=quiet, collated=[])
    return quiet, report


def test_half_a_reordering_is_not_written_as_an_omission():
    quiet, report = _quiet('khemo maggo', 'maggo khemo')
    assert report['cambios de orden partidos'] == 1
    assert [x['Se'] for x in quiet.values()] == ['otro']


def test_a_silence_beside_the_witness_text_is_not_written_as_an_omission():
    """`_class_b` sets aside the silence of a row; `_hush` reads the same map."""
    from foureditions.alignment import collate as c
    row, quiet = ['maggo', ''], {}
    args = (quiet, {'Be': 'maggo', 'Se': ''}, 3, 'maggo', [], set(), {'Se': (0, 5)}, 2, row)
    c._hush(*args, {}, {id(row): {'Se'}})
    assert quiet == {3: {'Se': 'otro'}}


def test_a_true_omission_is_still_written_as_one():
    quiet, _ = _quiet('khemo maggo', 'khemo')
    assert [x['Se'] for x in quiet.values()] == ['om.']


def _coherence(*entries) -> tuple:
    from foureditions.alignment import collate as c
    report = {}
    out = c._coherence([c.Variant(p, b, r, {}) for p, b, r in entries], report)
    return [(v.base, v.readings) for v in out], report


def test_an_absorbed_reading_is_shared_out_for_every_witness():
    out, report = _coherence(
        (1, 'dukkhasamudayaṃ', {'Ee': 'dukkhasamudayam ariyasaccam',
                                'Ce': 'dukkhasamudayam ariyasaccam'}),
        (2, 'ariyasaccaṃ', {'Ee': '', 'Ce': ''}))
    assert out == [('dukkhasamudayaṃ', {'Ee': 'dukkhasamudayam', 'Ce': 'dukkhasamudayam'}),
                   ('ariyasaccaṃ', {'Ee': 'ariyasaccam', 'Ce': 'ariyasaccam'})]
    assert report['coherencia: lectura repartida'] == 2


def test_an_absorbed_reading_does_not_undo_the_one_before():
    out, _ = _coherence((1, 'alpha', {'Ee': 'alphā bhavati'}),
                        (2, 'bhavati', {'Ee': '', 'Ce': 'bhavanti gacchati'}),
                        (3, 'gacchati', {'Ce': ''}))
    assert out == [('alpha', {'Ee': 'alphā'}),
                   ('bhavati', {'Ee': 'bhavati', 'Ce': 'bhavanti'}),
                   ('gacchati', {'Ce': 'gacchati'})]


@pytest.fixture(params=['c', 'python'])
def join(request):
    """`_join_divisions` by each of its two implementations."""
    from foureditions.alignment import collate as c
    if request.param == 'python':
        return lambda base, witness: str(c._join_divisions_py(base, witness, {}))
    if c._prep_fast is None:
        pytest.skip('prep_fast is not compiled')
    return lambda base, witness: str(c._prep_fast.join_divisions(
        c, base, witness, {}, frozenset(), frozenset()))


@pytest.mark.parametrize('base, witness', [
    ('atha bhagavati pasanno', 'atha bhagavā iti pasanno'),
    ('tena neva hoti', 'tena no iva hoti'),
    ('samaṇāti vuccati', 'samaṇo iti vuccati'),
])
def test_a_vowel_the_junction_cannot_leave_does_not_join(join, base, witness):
    assert join(base, witness) == witness


@pytest.mark.parametrize('base, witness', [
    ('anekapariyāyenāvuso vuttaṃ', 'anekapariyāyena āvuso vuttaṃ'),      # a + ā → ā
    ('ime nābhinandati dhamme', 'ime na abhinandati dhamme'),            # a + a → ā
    ('evaṃ tassuddānaṃ hoti', 'evaṃ tassa uddānaṃ hoti'),                # a + u → u
    ('bhikkhu nopanibajjhate idha', 'bhikkhu na upanibajjhate idha'),    # a + u → o
    ('evaṃ sohaṃ bhante', 'evaṃ so ahaṃ bhante'),                        # o + a → o
    ('evaṃ upadaheyyāti vuttaṃ', 'evaṃ upadaheyya iti vuttaṃ'),          # a + i → ā
    ('evaṃ vuccatāvuso rūpaṃ', 'evaṃ vuccati āvuso rūpaṃ'),              # i + ā → ā
    ('tato satasahassito kappe', 'tato satasahasse ito kappe'),          # e + i → i
    ('idaṃ evamassa vacanaṃ', 'idaṃ evaṃ assa vacanaṃ'),                 # ṃ + a → ma
])
def test_a_vowel_the_junction_leaves_joins_as_before(join, base, witness):
    assert join(base, witness) == base
