"""The corrections of the digital text of Sᵉ (`editorial/se/correcciones.json`): what the book prints, put when it is read."""
import pytest

from foureditions.sources import se

LINES = ('page number: 1', 'ḷahudukkhā bahūpāyāsā', 'page number: 2', 'kālikā kāmā ḷahudukkhā 1-', 'evamme sutaṁ',
         'footnote: 1 ma. ḷahudukkhā')


def put(monkeypatch, times=1, de='ḷahudukkhā'):
    row = {'volumen': 15, 'pagina': 2, 'de': de, 'a': 'bahudukkhā', 'veces': times}
    monkeypatch.setattr(se, 'corrections', lambda: {15: {2: [row]}})
    return se._corrected('15-Samyutta-1.txt', LINES)


def test_only_its_page_and_not_the_notes(monkeypatch):
    assert put(monkeypatch) == LINES[:3] + ('kālikā kāmā bahudukkhā 1-',) + LINES[4:]


@pytest.mark.parametrize('wrong', [{'times': 2}, {'de': 'dukkhalahu'}])
def test_one_that_does_not_fit_is_an_error(monkeypatch, wrong):
    with pytest.raises(se.SEError):
        put(monkeypatch, **wrong)


def test_the_text_comes_as_the_book_prints_it():
    if not se.corrections():
        pytest.skip('no corrections')
    text = se.page(15, 15).text
    assert 'bahudukkhā' in text and 'ḷahudukkhā' not in text
