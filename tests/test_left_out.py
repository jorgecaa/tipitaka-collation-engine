"""What the two texts show and no note told (`alignment/left_out.py`), and the proofs that go with it."""
import pytest

from foureditions.accelerators import xml_fast
from foureditions.alignment import left_out as L
from foureditions.apparatus import collated, printed_text as T, xml_notes_new_style as J
from foureditions.research.precision import measure_uncovered_sites as M

BEFORE = 'cattārome brāhmaṇa dhammā diṭṭhadhammahitāya saṃvattanti sukhāya honti idha pana'.split()
AFTER = 'samparāyahitāya bhavanti katame cattāro saddhāsampadā sīlasampadā cāgasampadā paññāsampadā'.split()


def found(base, said, notes=(), base_marks=(), marks=(), **more):
    got = L.left_out(BEFORE + base.split() + AFTER, BEFORE + said.split() + AFTER, base_marks, marks, list(notes), **more)
    n = len(BEFORE)
    return [(a - n, b - n, c - n, d - n, order) for a, b, c, d, order in got]


def test_a_change_of_order_is_told_whole():
    assert found('kulaputtassa ete', 'ete kulaputtassa') == [(0, 2, 0, 2, True)]
    assert found('rukkhā mahantā tattha', 'mahantā tattha rukkhā') == [(0, 3, 0, 3, True)]
    assert found('kulaputtassa ete', 'ete kulaputtassa', unit='Paṭṭh I.1') == [(0, 2, 0, 2, True)]


def test_a_difference_between_neighbours_that_agree_is_told_once():
    assert found('gacchati', 'gacchati puna') == [(1, 1, 1, 2, False)]
    assert found('ettha ca gacchati', 'ettha gacchati') == [(1, 2, 1, 1, False)]
    n = len(BEFORE)
    assert found('ettha ca gacchati', 'ettha gacchati', notes=[(n + 1, n + 2)]) == []
    assert found('gacchati', 'gacchati puna', unit='Paṭṭh I.1') == []


@pytest.mark.parametrize('base, said', [
    ('gacchati', 'gacchati x'), ('gacchati', 'gacchati nis'), ('nābhinandati', 'na abhinandati'),
    ('saṃyojanaṃ', 'saññojanaṃ'), ('sañcetanikaṃ', 'saṃc'), ('gacchati', 'gacchati dutiyavaggo'),
    ('gacchati', 'gacchati pāṭhā dissanti'), ('gacchati', 'gacchati paccanīkapuggalokāsa'),
    ('no hetaṃ bhante', 'tasmā ti hānanda yaṃ kiñci rūpam')])
def test_what_is_no_reading_is_not_told(base, said):
    assert found(base, said) == []


def test_one_word_missing_of_two_alike_is_not_told_twice():
    n = len(BEFORE)
    assert len(found('laddhaṃ laddhaṃ gacchati', 'laddhaṃ gacchati')) == 1
    for k in (0, 1):
        assert found('laddhaṃ laddhaṃ gacchati', 'laddhaṃ gacchati', notes=[(n + k, n + k + 1)]) == []
    for said in ('aniccā iti gacchati', 'aniccā aniccā gacchati'):
        assert len(found('aniccā gacchati', said)) == 1
        assert found('aniccā gacchati', said, notes=[(n, n + 1)]) == []
    # `anupubbena yena rājagahaṃ yena`: the words added may be the ones before `yena`, or the ones after it
    said = 'anupubbena yena rājagahaṃ yena gacchati'
    assert len(found('anupubbena yena gacchati', said)) == 1
    for k in (0, 1):
        assert found('anupubbena yena gacchati', said, notes=[(n + k, n + k + 1)]) == []
    assert L.slides('a b b c'.split(), 1, 2) == (1, 3) and L.slides('a b c'.split(), 1, 1) == (1, 1)


def test_nothing_is_told_beside_an_abbreviation():
    n = len(BEFORE)
    assert found('gacchati', 'gacchati puna', base_marks=[n + 1]) == []
    assert found('gacchati', 'gacchati puna', marks=[n + 2]) == []


def test_a_passage_paired_with_another_like_it_is_not_told():
    base = BEFORE + ['khīrassa'] + AFTER + ['atha'] * 3 + BEFORE + ['nonītassa'] + AFTER
    said = BEFORE + ['nonītassa'] + AFTER
    assert not [x for x in L.left_out(base, said, (), (), []) if base[x[0]:x[1]] == ['khīrassa']]


@pytest.mark.parametrize('a, b, same', [
    ('nābhinandati', 'na abhinandati', True), ('na karoti', 'karoti', False), ('ca me', 'ca', False),
    ('etaṃ avoca', 'etadavoca', True), ('evampi', 'evaṃ', False), ('cha disā', 'chadidisā', False),
    ('nakkhamatīti', 'na khamatīti', True), ('labhate sukhanti', 'labhe sukhan ti', False)])
def test_the_same_words_joined_or_divided(a, b, same):
    assert L.joined(a, b) is same and L.joined(b, a) is same


def test_two_words_the_other_way_about_are_worded_as_the_model_does():
    assert J.shown_text('dhammā ca] Cᵉ ca dhammā', set(), 'dhammā ca') == 'dhammā ca] Cᵉ inverts'
    assert J.shown_text('Cᵉ Sᵉ ca dhammā', set(), 'dhammā ca') == 'Cᵉ Sᵉ invert'
    assert J.shown_text('Cᵉ Sᵉ ca dhammā', {'Ce'}, 'dhammā ca') == 'Sᵉ inverts'
    assert J.shown_text('Cᵉ ca dhammo', set(), 'dhammā ca') == 'Cᵉ ca dhammo'


def test_a_word_split_after_a_closing_quotation_mark_is_one():
    raw = '<hi>‘‘sikkhā karaṇīyā’’</hi>ti.'
    a, b = raw.index('karaṇīyā'), raw.index('ti.')
    flow = [('karaṇīyā', a, a + 8, {}), ('ti', b, b + 2, {})]
    assert collated._joined_py(flow, raw) == xml_fast.joined(flow, raw) == (['karaṇīyāti'], [0], [1])


def test_a_spelling_beside_it_does_not_hide_a_reading():
    base = BEFORE + ['gacchati'] + AFTER
    said = ['hontī' if w == 'honti' else w for w in BEFORE] + ['āgacchati'] + AFTER
    n, printed = len(BEFORE), T.Printed(base, {'Ce': said})
    assert not printed.stands('Ce', n, n + 1, 'āgacchati', [])
    with T.plainly():
        assert printed.anew().stands('Ce', n, n + 1, 'āgacchati', [])
    assert printed.prints('Ce', n, n + 1, 'āgacchati') and not printed.prints('Ce', n, n + 1, 'gacchati')
    assert L.paired(base, said, n, n + 1, 'āgacchati', (0, len(said)))
    assert not L.paired(base, said, n, n + 1, 'upagacchati', (0, len(said)))


def test_what_the_new_style_does_not_owe():
    due = lambda a, b, w='Ee': M.not_due(a.split(), b.split(), [False] * len(a.split()), w)
    assert due('cittassa upakkileso', 'c u') and due('atthāpatti', 'a ā') and due('payoge dukkaṭaṃ', 'pay dukk')
    assert due('rathoti', 'ratho ti qnullq') and due('', 'ajjhattikaduka', 'Ms')
    assert due('ādikammikassāti acelakasikkhāpadaṃ niṭṭhitaṃ', 'ādikammikassā ti')
    for a, b in (('evampi', 'evaṃ'), ('carantaṃ', 'caraṃ'), ('na karoti', 'karoti'), ('ca', ''), ('', 'ca'),
                 ('vīriyaṃ', 'viriyaṃ')):
        assert not due(a, b), (a, b)


def test_a_change_of_order_is_one_place():
    base, said = 'a so bhikkhu gacchati'.split(), 'a bhikkhu so gacchati'.split()
    assert M.order_once(base, said, [(1, 1, 1, 2), (2, 3, 3, 3)]) == [(1, 3, 1, 3)]
