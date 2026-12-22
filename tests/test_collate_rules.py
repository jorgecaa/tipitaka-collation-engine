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
                   ('bhavati', {'Ce': 'bhavanti'}),      # Eᵉ reads the base word: no reading
                   ('gacchati', {})]


def test_a_shared_out_word_equal_to_the_base_is_agreement():
    """SN 4.8: Cᵉ prints the title and the opening word as the base does; Eᵉ keeps its omission."""
    from foureditions.alignment import collate as c
    v = c.Variant(1, 'nandatisuttaṃ', {'Ce': 'nandatisuttaṃ evaṃ', 'Ke': 'nandanasuttaṃ'}, {})
    w = c.Variant(2, 'evaṃ', {'Ce': '', 'Ee': ''}, {})
    agree, quiet = {}, {1: {'Ce': 'otro', 'Ke': 'otro'}, 2: {'Ce': 'om.', 'Ee': 'om.'}}
    out = c._with_concord(c._coherence([v, w], {}, agree, quiet, set()),
                          agree, quiet, ['Ce', 'Ee', 'Ke'])
    assert [x.readings for x in out] == [{'Ke': 'nandanasuttaṃ'}, {'Ee': ''}]
    assert [x.concord for x in out] == [('Ce',), ('Ce',)]
    assert 'Ce' not in out[0].quiet and 'Ce' not in out[1].quiet


def test_the_shared_out_words_are_no_longer_told_as_an_omission():
    """The map of silences follows the repair: were the reading taken away later, the note must
    not say that the edition omits a word it prints."""
    from foureditions.alignment import collate as c
    v = c.Variant(1, 'vādantu', {'Ce': 'vadatu dundubhi', 'Ee': 'vadatu dundubhī'}, {})
    w = c.Variant(2, 'dundubhī', {'Ce': '', 'Ee': ''}, {}, page={'Ee': 'Ja VI 580'})
    agree = {}
    quiet = {1: {'Ce': 'otro', 'Ee': 'otro'}, 2: {'Ce': 'om.', 'Ee': 'om.'}}
    c._OTHER_TEXT.clear()
    c._OTHER_TEXT[1, 'Ce'] = (1, 'vadatu dundubhi')
    out = c._with_concord(c._coherence([v, w], {}, agree, quiet, set()),
                          agree, quiet, ['Ce', 'Ee'])
    c._OTHER_TEXT.clear()
    assert [x.readings for x in out] == [{'Ce': 'vadatu', 'Ee': 'vadatu'},
                                         {'Ce': 'dundubhi'}]
    assert [x.quiet for x in out] == [{'Ce': 'otro', 'Ee': 'otro'}, {'Ce': 'otro'}]
    assert [x.concord for x in out] == [(), ('Ee',)]
    assert out[0].other['Ce'] == 'vadatu' and out[1].other == {'Ce': 'dundubhi'}
    assert agree == {2: {'Ee': 'Ja VI 580'}}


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
