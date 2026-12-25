"""Each paragraph of the VRI falls opposite its own in Mᵉ (`research/measure_ms_paragraphs.py`)."""
import json

import pytest

ms = pytest.importorskip('ms')
pytestmark = pytest.mark.skipif(not ms.archivos(), reason='sin la copia ms-pli/')

from foureditions.research import measure_ms_paragraphs as M          # noqa: E402


@pytest.fixture(scope='module')
def kept():
    with open(M.OUT + '.json', encoding='utf-8') as fh:
        return json.load(fh)


@pytest.mark.parametrize('name', ['vin01m', 'abh02m', 's0501m', 's0302m'])
def test_no_book_has_fewer_paragraphs_in_their_place_than_when_measured(name, kept):
    _, now, _ = M.book(name)
    before = kept['books'][name]
    assert now['paragraphs'] == before['paragraphs']
    assert now['whole'] >= before['whole']
    assert now.get('marks: near', 0) >= before.get('marks: near', 0)


def test_the_paragraphs_agree_with_the_numbers_of_the_edition(kept):
    """The pairing does not read those numbers: it is a check from outside."""
    every = kept['all']
    assert every['whole'] / every['paragraphs'] > .99
    assert every['marks: near'] / every['marks'] > .98


def test_every_section_of_the_patthana_has_its_own_text():
    shares = [b / a for a, b in M.sections('Paṭṭh III.1')]
    assert len(shares) > 100 and min(shares) >= .7
