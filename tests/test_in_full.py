"""`verification/in_full.py`: three routes on Cᵉ's page for a passage written out where the VRI
abbreviates (docs/PLAN-peyyalas-ce.md, phase 4)."""
import pytest

from foureditions.verification import in_full as F
from foureditions.verification import verify as ve

BEFORE = 'ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati jetavane tatra kho bhikkhū āmantesi vedanā aniccā'
PASSAGE = 'yaṃ dukkhaṃ tadanattā yadanattā netaṃ mama nesohamasmi'
AFTER = 'saññāya nibbindati virajjati vimuccati ñāṇaṃ hoti khīṇā jāti'


@pytest.fixture
def ce(monkeypatch):
    """Cᵉ's page is the text given."""
    from foureditions.sources import bjt

    def put(text):
        F.page_words.cache_clear()
        monkeypatch.setattr(bjt, 'text', lambda file, first, last: text)
    yield put
    F.page_words.cache_clear()


def _claim(**more):
    as_letters = lambda t: [ve.letters(w) for w in t.split()]          # noqa: E731
    return {'before': as_letters(BEFORE), 'after': as_letters(AFTER), 'words': 7,
            'start': as_letters(PASSAGE)[:3], 'from': 'sn-3:10', 'to': 'sn-3:10', **more}


def test_a_passage_written_out_is_borne_out_by_the_three_routes(ce):
    ce(f'{BEFORE}, {PASSAGE}. {AFTER}')
    assert all(F.routes(_claim()).values()) and F.demonstrated(_claim())


def test_the_same_note_three_words_off_is_not(ce):
    ce(f'{BEFORE}, {PASSAGE}. {AFTER}')
    for by in (3, -3):
        assert not F.demonstrated(F.moved(_claim(), by))


def test_an_edition_that_abbreviates_there_or_reads_as_the_vri_is_not_borne_out(ce):
    ce(f'{BEFORE} …pe… {AFTER}')
    assert not any(F.routes(_claim()).values())
    ce(f'{BEFORE} …pe… {PASSAGE} {AFTER}')              # its mark where the VRI has its own
    assert not F.demonstrated(_claim())


def test_the_edition_may_divide_the_words_otherwise(ce):
    ce(f'{BEFORE}, yaṃdukkhaṃ tadanattā yadanattā netaṃ mama nesohamasmi. {AFTER}')
    assert F.demonstrated(_claim())


def test_the_routes_hold_at_one_place(ce):
    """The passage begins after the right words here, and its end is found there: one route each."""
    ce(f'{BEFORE}, {PASSAGE}. idaṃ aññaṃ kiñci dhammaṃ {PASSAGE} {AFTER}')
    assert sum(F.routes(_claim()).values()) == 1


def test_two_routes_are_not_enough(monkeypatch):
    """Jorge, 2026-12-23: with two, 2.8 % of the notes moved three words passed."""
    for failing in F.ROUTES:
        monkeypatch.setattr(F, 'routes', lambda *a: {r: r != failing for r in F.ROUTES})
        assert not F.demonstrated(_claim())


def test_a_fabricated_page_is_read_in_place_of_the_real_one():
    page = F.words_of(f'{BEFORE}, {PASSAGE}. {AFTER}')
    assert F.demonstrated(_claim(**{'from': ''}), page)


def test_what_a_fabricated_edition_writes_at_the_mark():
    """whole, a beginning, the middle left out, or nothing: the words kept and its own mark."""
    import random
    from foureditions.research.precision import measure_in_full_truth as M
    from foureditions.verification import ground_truth
    words = PASSAGE.split()
    for kind, last, kept in (('whole', False, 7), ('head', True, None), ('inside', False, None),
                             ('same', True, 0)):
        text, own, out = M._written(words, kind, random.Random(1), ground_truth, 0)
        assert [w for w in text if w != '…pe…'] == own and len(own) + out == 7
        assert ('…pe…' in text) == (kind != 'whole') and (text[-1] == '…pe…') == last
        assert kept is None or len(own) == kept


def test_without_pages_nothing_is_borne_out(ce):
    ce(f'{BEFORE}, {PASSAGE}. {AFTER}')
    for more in ({'from': ''}, {'to': 'sn-4:10'}, {'from': 'sn-3:x'}):
        assert not any(F.routes(_claim(**more)).values())


def test_the_mark_is_moved_by_words_not_by_marks():
    claim = {'before': ['a', 'b', ve.MARK, 'c'], 'after': ['d', ve.MARK, 'e', 'f', 'g']}
    on, back = F.moved(claim, 3), F.moved(claim, -3)
    assert on['before'][-4:] == ['d', ve.MARK, 'e', 'f'] and on['after'] == ['g']
    assert back['before'] == [] and back['after'][:4] == ['a', 'b', ve.MARK, 'c']
    assert F.moved(claim, 5) is None


def test_the_verification_asks_it_only_of_what_has_been_measured():
    """Jorge, 2026-12-24: by class. `in full in part` in Cᵉ; not a whole passage, nor another edition."""
    claim = {'texto': '', '_antes': ['a'], 'edicion': 'Ce',
             'pasaje': {'reading': 'a b', 'full': 'partial', 'full-words': '1', 'full-from': 'x:1', 'full-to': 'x:1'}}
    assert ve.IN_PART == ('Ce',)
    assert ve.passage_claim({**claim, 'pasaje': {**claim['pasaje'], 'full': 'true'}}) is None
    assert ve.passage_claim({**claim, 'pasaje': {'full': 'partial'}}) is None
    for edition in ('Ee', 'Se', 'Ke', 'Ms'):
        assert ve.passage_claim({**claim, 'edicion': edition}) is None
