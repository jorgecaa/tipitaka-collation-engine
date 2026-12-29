"""The units in quarantine that can be collated (`alignment.quarantine_release`)."""
import types

from foureditions.alignment import quarantine_release as qr
from foureditions.config import unit_table as ut


def test_a_row_needs_two_editions_that_have_its_words():
    assert qr.decide({'se': 0.95, 'pts': 0.4}, {}) is None
    assert qr.decide({'pts': 0.8, 'bjt': 0.9}, {}) == {}
    # AN 9.1: the four have it
    assert qr.decide({'se': 0.92, 'ke': 0.91, 'pts': 0.85, 'bjt': 0.92}, {'se': 0.02}) == {}


def test_a_doubtful_locator_is_left_aside_and_the_others_stay():
    # SN 55.21: the Siamese lines are of another text
    assert qr.decide({'se': 0.03, 'pts': 0.83, 'bjt': 0.92}, {}) == {'se': 'otro texto'}
    # SN 46.45 and 46.47: the same Siamese lines for both
    assert qr.decide({'se': 0.9, 'pts': 0.8, 'bjt': 0.9}, {'se': 0.7}) == {'se': 'líneas de otra fila'}
    # Eᵉ and Cᵉ go by pages: the collation sets them aside, not this
    assert qr.decide({'se': 0.9, 'ke': 0.9, 'pts': 0.1}, {}) == {}


def test_lines_claimed_by_another_row():
    def row(name, lines, *flags):
        return {'id': name, 'se': {'file': 'f', 'lines': lines}, 'flags': list(flags)}
    units = [row('a', '1-10', 'quarantine'), row('b', '10-20'), row('c', '13-20', 'quarantine'), row('d', '30-34;40', 'quarantine')]
    assert qr.claimed_too(units, 'se') == {'a': 0.1, 'c': 1.0, 'd': 0.0}
    assert qr.lines_of(units[3]['se']) == {30, 31, 32, 33, 34, 40}


def test_the_words_are_compared_by_their_letters():
    assert qr.share(['saṅkhāraṃ', 'evaṃ', 'kho'], ['saṃkhāram', 'Evam', 'ca']) == 2 / 3


def test_a_passage_cut_in_two_is_told_by_its_lines():
    passage = types.SimpleNamespace(number='21', text='gāthā\n2. Vassakārasuttaṃ')
    title = types.SimpleNamespace(number='21', text='2. Vassakārasuttaṃ')
    verse = types.SimpleNamespace(number='21', text='gāthā')
    assert qr.pieces('f', [title], [passage]).isdisjoint(qr.pieces('f', [verse], [passage]))
    assert qr.pieces('f', [title], [passage]) < qr.pieces('f', [passage], [passage])


def test_a_released_row_bounds_only_another():
    from foureditions.alignment import collate
    out, never, still = ({'id': 'X', 'flags': f} for f in ([ut.RELEASED_FLAG], [], ['quarantine']))
    assert not collate.in_quarantine(out)
    assert collate.passed_over(out, never) and not collate.passed_over(out, out)
    assert not collate.passed_over(never, out) and collate.passed_over(still, out)


def test_the_page_of_the_pts_against_the_mark_of_the_vri():
    def row(ref, page, book='SN'):
        return {'book': book, 'pts': {'ref': ref}, 'cst': {'pages': {'pts': {'volume': 4, 'page': page}}}}
    assert qr.other_page(row('S iv 87,9', 64)) and qr.other_page(row('S v 334,15', 335))
    assert not qr.other_page(row('S iv 64,2', 64)) and not qr.other_page(row('S iv 65', 64))
    assert not qr.other_page(row('Vin iv 87', 64, 'Vin')) and not qr.other_page({'book': 'SN'})


def _table():
    return [{'id': 'X', 'se': {'file': 'f', 'lines': '1-9'}, 'pts': {'ref': 'S i 1'}, 'flags': ['ke:ausente', 'se:solape', 'quarantine']}]


def test_the_layer_takes_the_row_out_of_quarantine():
    layer = {'X': {'comparte': {}, 'sin': {'se': {'antes': 'f:1-9', 'por': 'otro texto'}}}}
    [u] = ut.release(_table(), layer)
    assert 'se' not in u and u['pts'] and u['flags'] == ['se:solape', ut.RELEASED_FLAG]


def test_the_layer_holds_only_while_the_table_is_the_same():
    layer = {'X': {'comparte': {}, 'sin': {'se': {'antes': 'f:1-8', 'por': 'otro texto'}}}}
    assert ut.release(_table(), layer) == _table()
    out_already = [{**_table()[0], 'flags': []}]
    assert ut.release([dict(out_already[0])], {'X': {'comparte': {}, 'sin': {}}}) == out_already
