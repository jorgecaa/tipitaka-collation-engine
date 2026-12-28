"""A reading set aside stands if, in the base, it gives what the edition prints (`printed_text`, 2026-12-26)."""
import pytest

from foureditions.apparatus import collated, printed_text as pt
from foureditions.verification import verify

BASE = ('evaṃ me sutaṃ ekaṃ samayaṃ bhagavā rājagahe viharati yādisakaṃ saraṃ ākaṅkhāma tādisakaṃ saraṃ '
        'ṭhānaso paṭilabhāma tena kho pana samayena āyasmā anuruddho divāvihāraṃ gato hoti').split()
AT = BASE.index('saraṃ')


def _stands(printed: str, a: int, b: int, reading: str, others=()) -> bool:
    return pt.Printed(BASE, {'Se': printed.split()}).stands('Se', a, b, reading, list(others))


def _with(a: int, b: int, reading: str) -> str:
    return ' '.join(BASE[:a] + reading.split() + BASE[b:])


def test_a_reading_the_edition_prints_stands_and_another_does_not():
    printed = _with(AT, AT + 1, 'saddaṃ')
    assert _stands(printed, AT, AT + 1, 'saddaṃ')
    assert not _stands(printed, AT, AT + 1, 'rūpaṃ')
    assert not _stands(printed, AT, AT + 1, '')


def test_an_omission_stands_only_where_the_words_are_missing():
    assert _stands(_with(AT, AT + 1, ''), AT, AT + 1, '')
    assert not _stands(' '.join(BASE), AT, AT + 1, '')


def test_it_leans_on_the_readings_beside_it():
    printed = _with(AT, AT + 2, 'saddaṃ icchāma')
    assert not _stands(printed, AT, AT + 1, 'saddaṃ')
    assert _stands(printed, AT, AT + 1, 'saddaṃ', [(AT + 1, AT + 2, 'icchāma')])


def test_the_edge_of_the_unit_is_not_decided_when_the_witness_goes_on():
    n = len(BASE)
    printed = _with(n - 1, n, 'ahosi')
    assert _stands(printed, n - 1, n, 'ahosi')
    assert not _stands(printed + ' atha kho āyasmā', n - 1, n, 'ahosi')


@pytest.mark.parametrize('lemma, reading, left_out', [
    ('subhāti', 'subhā paññāsanipātaṃ niṭṭhitaṃ', True), ('aññopi koci', 'añño koci4', True),
    ('saraṃ', 'saddaṃ', False), ('vaggo dutiyo', 'vaggo dutiyako', False)])
def test_titles_and_digits_are_left_to_their_rules(lemma, reading, left_out):
    assert pt.of_a_title(lemma, reading) is left_out


def test_the_verification_takes_what_the_text_let_in():
    claim = {'unidad': 'AN 8.46', 'edicion': 'Se', 'aparato': False, 'clase': 'lectura', 'impreso': True}
    assert verify._of_the_routes(claim, {'letras': False, 'orden': True})[:2] == (True, '')
    assert not verify._of_the_routes({**claim, 'impreso': None}, {'letras': False, 'orden': True})[0]


def test_visual_confusion_is_not_a_reason_the_rule_reaches():
    assert collated.PRINTED_TEXT
    assert not 'confusión visual de la escritura cingalés (Ce): v~c'.startswith(collated.PRINTED_TEXT_REASONS)


SAID = ('yassa cakkhāyatanaṃ uppajjati tassa rūpāyatanaṃ uppajjatīti sacakkhukānaṃ upapajjantānaṃ tesaṃ '
        'cakkhāyatanañca uppajjati rūpāyatanañca uppajjati').split()
PRINTED = ['uppajjantānaṃ' if w == 'upapajjantānaṃ' else w for w in SAID]


def _of_the_pts(words: list, short: dict) -> bool:
    own, a = pt.Paragraphs([(0, len(SAID), words, short)]), SAID.index('upapajjantānaṃ')
    return pt.Printed(SAID, {'Ee': own}).stands('Ee', a, a + 1, 'uppajjantānaṃ', [])


def test_the_words_the_pts_cuts_short_do_not_stop_the_comparison():
    assert _of_the_pts(PRINTED, {1: 6, 2: 5, 9: 6})
    assert not _of_the_pts(SAID, {1: 6, 2: 5, 9: 6})


def test_what_the_base_lends_to_a_cut_word_does_not_count_for_the_margin():
    """With one letter of each word after `tesaṃ`, the margin goes on to the difference further on."""
    printed = [*PRINTED[:-1], 'nirujjhati']
    assert _of_the_pts(printed, {})
    assert not _of_the_pts(printed, {9: 1, 10: 1, 11: 1})


def test_the_sections_of_the_pts_of_the_patthana_are_over_the_words_of_the_base():
    """`hetupaccayā …pe…`: what it leaves out is lent by the base, and has no letter of its own."""
    from foureditions.alignment import patthana_align as pa, patthana_windows as pw
    base = [x for s in pw.sections('Paṭṭh I.2') for x in pa.prepare(pw.text_of(s, 'vri').split(), 'vri').text]
    got = pt.sections('Paṭṭh I.2')
    assert got and all(0 <= a < b <= len(base) for a, b, _, _ in got)
    assert all(x[1] <= y[0] for x, y in zip(got, got[1:]))
    assert all(0 <= k < len(said) and n <= len(pt.fold(said[k])) for _, _, said, short in got for k, n in short.items())
    assert any(0 in short.values() for _, _, _, short in got)


def _note(lemma: str, reading: str, s: str = 'Ms', start: str = '', end: str = '') -> dict:
    at = {s: {'start': (start, 1), 'end': (end or start, 1)}} if start else {}
    return {'lema': lemma, 'posicion': 9, 'testigos': {s: {'lectura': reading}}, 'direcciones': at}


def test_a_label_of_the_mahasangiti_is_no_reading():
    """`ds1.1:22.0` «Dassanenapahātabbattika» is a heading and `ds2.2.2:57.11` «Vatthutikaṃ» a closing."""
    out = collated._not_a_reading
    assert out(_note('dhammā', 'dhammā dassanenapahātabbattika', start='ds1.1:21.1', end='ds1.1:22.0'), 'Ms')
    assert out(_note('vatthu', 'vatthu vatthutikaṃ', start='ds2.2.2:57.10', end='ds2.2.2:57.11'), 'Ms')
    assert out(_note('vatthu', 'vatthuṃ'), 'Ms')                    # its place is not known
    assert not out(_note('vīmaṃsīti', 'vimaṃsīti', start='mnd11:124.1'), 'Ms')
    assert not out(_note('vatthu', 'vatthuṃ', 'Se'), 'Se')


def test_an_abbreviation_is_no_reading():
    assert collated._not_a_reading(_note('kaṇha dukkhaṃ', 'pe', 'Ce'), 'Ce')
    assert collated._not_a_reading(_note('paṭicca', 'paṭicca saṅkhittaṃ', start='patthana6.1:280.1'), 'Ms')
    assert not collated._not_a_reading(_note('evaṃ pe', 'evam pe', 'Ce'), 'Ce')
    assert not collated._not_a_reading(_note('hetuyā', 'saṅkhittaṃ hetuyā ekaṃ', 'Ce'), 'Ce')


def _together(printed: str, a: int, b: int, reading: str, others=()) -> bool:
    return pt.Printed(BASE, {'Se': printed.split()}).stands_together('Se', a, b, reading, list(others))


def test_two_readings_set_aside_are_proved_together():
    printed = _with(AT, AT + 2, 'saddaṃ icchāma')
    assert _together(printed, AT, AT + 1, 'saddaṃ', [(AT + 1, AT + 2, 'icchāma')])
    assert _together(printed, AT + 1, AT + 2, 'icchāma', [(AT, AT + 1, 'saddaṃ')])
    assert not _together(printed, AT, AT + 1, 'saddaṃ', [(AT + 1, AT + 2, 'gacchāma')])


def test_words_badly_shared_out_between_two_notes_do_not_stand():
    printed = _with(AT, AT + 2, 'saddaṃ')                       # it reads «saddaṃ» for «saraṃ» and omits «ākaṅkhāma»
    assert _together(printed, AT, AT + 1, 'saddaṃ', [(AT + 1, AT + 2, '')])
    assert _stands(printed, AT, AT + 1, '', [(AT + 1, AT + 2, 'saddaṃ')])
    assert not _together(printed, AT, AT + 1, '', [(AT + 1, AT + 2, 'saddaṃ')])


def test_a_little_more_than_the_least_cost_is_let_pass_where_no_word_is_misplaced():
    """Vin VIII.15, Sᵉ and Kᵉ: `paṭhamapārājike` for `kāyato ca cittato ca samuṭṭhāti na vācato`."""
    base = 'ekena samuṭṭhānena samuṭṭhāti kāyato ca cittato ca samuṭṭhāti na vācato anādariyaṃ'.split()
    assert pt.shared_out(base, 2, 7, '', [(8, 10, 'paṭhamapārājike')], pt.OVER)
    assert not pt.shared_out(base, 2, 7, '', [(8, 10, 'paṭhamapārājike')])               # only in the Vinaya
    assert pt.shared_out(base, 8, 10, 'paṭhamapārājike', [(2, 7, '')], pt.OVER)
    base = 'na dhutatthāya na pāsādikatāya na apacayāya vīriyārambhāya'.split()      # `dhūtattāya` is the second word
    assert not pt.shared_out(base, 6, 7, 'dhūtattāya', [(0, 1, ''), (1, 2, ''), (2, 6, '')], pt.OVER)


def test_a_reading_does_not_stand_where_the_edition_has_the_words_of_the_base_as_well():
    printed = _with(AT, AT + 1, 'saddaṃ')
    assert _together(printed, AT, AT + 1, 'saddaṃ')
    assert not _together(' '.join([printed, *BASE]), AT, AT + 1, 'saddaṃ')


PASSAGE = 'vivekanissitaṃ virāganissitaṃ nirodhanissitaṃ vossaggapariṇāmiṃ'


@pytest.mark.parametrize('at, count, stands', [(0, 4, True), (0, 3, False), (0, 5, False), (1, 4, False), (-1, 4, False)])
def test_a_passage_in_full_stands_at_its_mark_and_with_its_length(at, count, stands):
    printed = _with(AT + 1, AT + 1, PASSAGE)
    a = AT + at
    reading = ' '.join([BASE[a], *PASSAGE.split()[:3]])
    assert pt.Printed(BASE, {'Se': printed.split()}).stands_in_full('Se', a, a + 1, reading, count, []) is stands


def test_the_verification_takes_a_passage_the_text_let_in():
    claim = {'unidad': 'SN 45.2', 'nota': 1, 'edicion': 'Ms', 'aparato': False, 'clase': 'in full', 'texto': '',
             'archivo': '', '_antes': ''}
    assert verify.verdict({**claim, 'impreso': True})[:2] == (True, '')
    assert not verify.verdict(claim)[0]


def test_a_remark_of_the_editors_is_no_reading():
    assert collated._not_a_reading(_note('ca upalabbhati', 'for rūpaṃ reading', 'Ee'), 'Ee')


def _open(reading: str, marks: dict, others=(), before: int = 0):
    """The PTS prints the base up to `reading`, abbreviates, and goes on further down."""
    text = pt.Printed(BASE, {'Ee': BASE[before:AT] + reading.split() + BASE[14:]}, None, marks)
    return text.stands_open('Ee', AT, AT + 1, reading, list(others), [])


def test_a_reading_beside_an_abbreviation_stands_by_the_other_side():
    assert _open('saddaṃ', {'': set(), 'Ee': {AT + 1}}) == []
    assert _open('saddaṃ', {'': set(), 'Ee': set()}) is None                      # nothing is abbreviated there
    assert _open('saddaṃ', {'': set(), 'Ee': {AT - 5}}, before=6) is None         # and the other side has too little
    assert _open('saddaṃ', {}) is None                                            # where it abbreviates is not known
    assert _open('dukkhena', {'': set(), 'Ee': {AT + 1}}) is None                 # nothing like the lemma


def test_a_word_the_edition_abbreviates_is_no_reading_of_it():
    assert _open('sa', {'': set(), 'Ee': {AT + 1}}) is None
    # «samaṇebhi aññehīti» with the two words before it under the mark (MN 11): the note takes in what is abbreviated
    text = pt.Printed(BASE, {'Ee': [*BASE[:4], 'saddaṃ', *BASE[AT + 1:]]}, None, {'': set(), 'Ee': {4}})
    assert text.stands_open('Ee', AT, AT + 1, 'saddaṃ', [], []) == []
    assert text.stands_open('Ee', AT - 1, AT + 1, 'saddaṃ', [], []) is None


def test_an_omission_beside_an_abbreviation_is_not_proved():
    assert _open('', {'': set(), 'Ee': {AT}}) is None


@pytest.mark.parametrize('proved', [True, False])
def test_what_leans_on_a_note_not_proved_does_not_stand(proved):
    printed = [*BASE[:AT - 2], 'vihāsi', BASE[AT - 1], 'saddaṃ', *BASE[14:]]
    text = pt.Printed(BASE, {'Ee': printed}, None, {'': set(), 'Ee': {AT + 1}})
    notes = [{'_k': 0, 'lema': 'viharati', 'posicion': AT - 1, 'testigos': {'Ee': {'lectura': 'vihāsi'}}},
             {'_k': 1, 'lema': 'saraṃ', 'posicion': AT + 1, 'testigos': {'Ee': {'lectura': 'saddaṃ'}}}]
    excluded = {(1, 'Ee'): ('puntaje bajo',)} | ({} if proved else {(0, 'Ee'): ('título',)})
    assert collated._stand_by_the_text(notes, {(1, 'Ee')}, excluded, (), text) == ({(1, 'Ee')} if proved else set())


@pytest.mark.parametrize('lemma, reading, left_out', [
    ('abhisamitoti aṭṭhamaṃ', 'abhisametoti', False),                  # SN 22.90: the text differs, besides the ordinal
    ('aniccasuttaṃ sāvatthinidānaṃ', 'sāvatthī', False),               # SN 22.137: the formula of the place is text
    ('apāyaṃ duggatiṃ vinipātaṃ', 'apāyaduggativinipātaṃ', False),     # SN 55.25: no title
    ('abhinandunti aṭṭhamaṃ', 'abhinandunti', True),                   # only the ordinal
    ('bāvīsatimavaggo', 'dvāvīsatimo vaggo', True),                    # Kv I.151: only the closing
    ('vaggo sattamo niṭṭhito tassuddānaṃ', 'uddānaṃ', True),           # Thag 1.70
    ('sammativāro niṭṭhito', 'sammativāraṃ niṭṭhitaṃ', True),          # Vin VIII.56
    ('kukkuṭajātakaṃ sucittapattachadana', 'chakkanipāte paṭhamo āvāriyavaggo', True),    # Ja 383: a title for a verse
    ('niṭṭhitaṃ', '', True),
    ('hohi vaggo', 'hohi7', True)])
def test_a_title_beside_a_reading_does_not_keep_it_out(lemma, reading, left_out):
    assert collated._left_to_the_titles('SN 22.90', lemma, reading) is left_out


@pytest.mark.parametrize('unit', ['Yam II.5', 'Paṭṭh V.1'])
def test_in_the_yamaka_and_the_patthana_any_title_keeps_a_reading_out(unit):
    assert collated._left_to_the_titles(unit, 'abhisamitoti aṭṭhamaṃ', 'abhisametoti')
    assert not collated._left_to_the_titles(unit, 'abhisamitoti', 'abhisametoti')
