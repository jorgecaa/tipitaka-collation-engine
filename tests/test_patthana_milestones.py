"""The milestones of the Paṭṭhāna (docs/PLAN-patthana.md, phase 2)."""
import pytest

from foureditions.alignment import patthana_milestones as pm


def keys(text: str, edition: str = 'vri') -> list:
    return [(m.kind, m.key) for m in pm.milestones(text.split(), edition).marks]


def fixed(base: str, other: str, edition: str = 'se') -> list:
    x, y = pm.milestones(base.split(), 'vri'), pm.milestones(other.split(), edition)
    return [(x.marks[p.base].key, y.marks[p.other].key, p.base, p.other) for p in pm.pair(x, y) if p.sure]


# ─────────────────────────────────────────────── finding them
def test_twenty_four_conditions_affirmed_and_denied():
    assert len(pm.CONDITIONS) == len(set(pm.CONDITIONS)) == len(pm.INITIALS) == 24
    for c in pm.CONDITIONS:
        assert keys(f'{c}paccayena paccayo') == [('condition', c)]
        assert keys(f'uppajjati na{c}paccayā') == [('condition', '-' + c)]


@pytest.mark.parametrize('edition, printed, key', [
    ('vri', 'naārammaṇapaccayā', '-ārammaṇa'), ('se', 'nāarammaṇapaccayā', '-ārammaṇa'),
    ('bjt', 'na ārammaṇa paccayā', '-ārammaṇa'), ('bjt', 'nārammaṇapaccayā', '-ārammaṇa'),
    ('se', 'nādhipatipaccayā', '-adhipati'), ('bjt', 'anantara…pe….', 'anantara'),
    ('bjt', 'hetupacca…pe….', 'hetu'), ('bjt', 'hetu pacca…pe….', 'hetu'), ('bjt', 'vigata-,', 'vigata'),
    ('pts', 'hetu- paccayena paccayo', 'hetu'), ('pts', 'atthip.', 'atthi'), ('pts', 'sahajāta°', 'sahajāta'),
    ('ms', 'natthipaccayena', 'natthi'), ('ms', 'nonatthipaccayā', '-natthi')])
def test_each_edition_in_its_spelling(edition, printed, key):
    assert keys(printed, edition) == [('condition', key)]


def test_counts_and_sums():
    assert keys('hetuyā satta, naārammaṇe nava') == [('count', 'hetu'), ('count', '-ārammaṇa')]
    assert keys('ā 5 naā 7 h-a-sj-n 3', 'pts')[1:] == [('count', '-ārammaṇa'),
                                                       ('sum', 'hetu+adhipati+sahajāta+nissaya')]
    whole = [('sum', 'hetu+sahajāta+nissaya+atthi+avigata')]
    assert keys('hetusahajātanissayaatthiavigatanti satta') == whole
    assert keys('hetusahajātanissayātthiavigatanti satta', 'se') == whole
    assert keys('hetusahajātanissayaatthiavigatan ti', 'pts') == whole


@pytest.mark.parametrize('printed', ['hetū …pe…', 'ariyā maggā…pe….', 'hetu sampayuttakānaṃ khandhānaṃ',
                                     'nīvaraṇasampayutte ceva', 'kammena', 'natthi'])
def test_what_is_not_one(printed):
    assert keys(printed, 'bjt') == []


def test_questions():
    asked = ('question', 'kusalaṃ|patica|akusalo')
    assert keys('hetupaccayā. kusalaṃ dhammaṃ paṭicca akusalo dhammo uppajjati')[1:] == [asked]
    x = keys('naakusalaṃ dhammaṃ paṭicca nakusalo dhammo uppajjati')
    assert x == keys('nākusalaṃ dhammaṃ paṭicca nakusalo dhammo uppajjati', 'se')
    assert x != keys('nakusalaṃ dhammaṃ paṭicca nakusalo dhammo uppajjati')


def test_what_is_answered_keeps_its_first_vowel():
    for a, b in (('kusalo', 'akusalo'), ('hetuko', 'ahetuko')):
        for joint in ('paṭicca', 'paccayā', 'saṃsaṭṭho', 'sahajāto', 'sampayutto', 'nissāya'):
            x, y = (keys(f'kusalaṃ dhammaṃ {joint} {w} dhammo uppajjati') for w in (a, b))
            assert len(x) == 1 and x[0][1].endswith('|' + pm.fold(a)) and y[0][1].endswith('|' + pm.fold(b))


def test_question_that_the_sinhala_edition_cuts():
    assert keys('. gantho noganthassa hetu…pe….', 'bjt') == [('question', 'gaṃtho|nogaṃthasa'), ('condition', 'hetu')]
    assert keys('. gantho noganthassa hetupaccayena paccayo', 'se') == [('condition', 'hetu')]


# ─────────────────────────────────────────────── pairing them
SLOTS = [f'{q} dhammaṃ paṭicca {a} dhammo uppajjati {c}paccayā {w} ekaṃ khandhaṃ paṭicca tayo khandhā.'
         for q, a, w in (('kusalaṃ', 'kusalo', 'kusalaṃ'), ('akusalaṃ', 'akusalo', 'akusalaṃ'))
         for c in ('hetu', 'ārammaṇa', 'adhipati', 'anantara', 'samanantara', 'sahajāta')]


def test_a_text_with_itself_is_all_fixed():
    text = ' '.join(SLOTS)
    n = len(pm.milestones(text.split(), 'vri').marks)
    assert [p[2:] for p in fixed(text, text)] == [(i, i) for i in range(n)] and n == 24


def test_exchanged_conditions_stay_in_their_slots():
    other = [*SLOTS]
    other[2], other[3] = other[2].replace('adhipati', 'anantara'), other[3].replace('anantara', 'adhipati')
    got = fixed(' '.join(SLOTS), ' '.join(other))
    assert all(i == j for *_, i, j in got)                       # none goes to its neighbour's
    assert not {i for *_, i, _ in got} & {5, 7}                  # and neither is a fixed point
    assert len(got) >= 18


def test_carried_formula_is_not_a_fixed_point():
    other = SLOTS[:3] + SLOTS[4:7] + [SLOTS[3]] + SLOTS[7:]
    assert 'anantara' not in [k for k, _, i, _ in fixed(' '.join(SLOTS), ' '.join(other)) if i < 12]


def test_missing_formula_does_not_shift_the_rest():
    other = SLOTS[:4] + SLOTS[5:]
    got = fixed(' '.join(SLOTS), ' '.join(other))
    assert {j - i for *_, i, j in got if i < 8} == {0} and {j - i for *_, i, j in got if i > 9} == {-2}


def test_number_of_a_count_is_not_asked():
    a = 'hetuyā satta ārammaṇe nava adhipatiyā dasa anantare satta'
    assert [p[2:] for p in fixed(a, a.replace('nava', 'tīṇi'))] == [(i, i) for i in range(4)]


def test_cells_cover_both_texts():
    a, b = ' '.join(SLOTS).split(), ' '.join(SLOTS[:4] + SLOTS[6:]).split()
    x, y = pm.milestones(a, 'vri'), pm.milestones(b, 'se')
    cells = pm.cells(x, y, pm.pair(x, y), len(a), len(b))
    assert [w for i, j, _, _ in cells for w in a[i:j]] == a
    assert [w for _, _, i, j in cells for w in b[i:j]] == b


def test_nothing_with_nothing():
    empty = pm.milestones([], 'vri')
    assert pm.pair(empty, empty) == [] and pm.cells(empty, empty, [], 0, 0) == [(0, 0, 0, 0)]


# ─────────────────────────────────────────────── on the bench
def test_no_moved_formula_in_another_slot():
    """The eight shortest units of the open part; all of them, in `measure_patthana_milestones`."""
    from foureditions.research.precision import measure_patthana_bench as bench
    from foureditions.research.precision import measure_patthana_milestones as measure
    books = sorted(bench.books('abierto'), key=lambda b: len(b['base']))[:8]
    for book in books:
        for sigla in measure.EDITIONS:
            n = measure.on_bench(book, sigla)['counts']
            assert n['exchanged, in another slot'] == n['carried, in a slot'] == 0, (book['unit'], sigla)
