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
