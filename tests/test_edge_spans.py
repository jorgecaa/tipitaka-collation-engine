"""The locators of Kᵉ and Sᵉ that stop short of their unit (`alignment.edge_spans`)."""
import collections
import json
import os

import pytest

from foureditions.alignment import edge_spans as es
from foureditions.config import unit_table as ut


def words(n, unit, of):
    return collections.Counter({unit: n, None: of - n})


def test_a_line_goes_to_the_unit_its_words_are_of():
    """SN 1.5: the second stanza of Kᵉ is of SN 1.5. The title below it is not counted: `ke._body_lines` takes it."""
    text = {99: ['a'] * 5, 100: ['b'] * 3, 101: ['c'] * 4, 105: ['t'] * 2, 106: ['d'] * 6}
    got = {99: words(5, 1, 5), 100: words(2, 1, 3), 101: words(4, 1, 4), 105: words(0, 1, 2), 106: words(6, 2, 6)}
    assert es.shares([99, 100, 101, 105, 106], text, {105}, got, [1, 2]) == [(1, 99, 101, 12, 11), (2, 106, 106, 6, 6)]


def test_text_of_no_unit_stays_out():
    text = {10: ['x'] * 9, 11: ['y'] * 9}
    got = {10: words(1, 1, 9), 11: words(2, 2, 9)}
    assert es.shares([10, 11], text, set(), got, [1, 2]) == []


def test_a_unit_without_a_locator_takes_only_its_own_lines():
    text = {n: ['w'] * 6 for n in (1, 2, 3, 4)}
    got = {1: words(6, 1, 6), 2: words(6, 7, 6), 3: words(5, 7, 6), 4: words(6, 2, 6)}
    assert [x[:3] for x in es.shares([1, 2, 3, 4], text, set(), got, [1, 7, 2])] == [(1, 1, 1), (7, 2, 3), (2, 4, 4)]


def test_no_locator_cuts_a_word_in_two():
    """Vin I.13 ended on «… vedanaṭṭassa ādi-», and the next line is «kammikassāti .»."""
    lines = {1: 'x .', 2: 'khittacittassa ādi-', 3: 'kammikassāti .', 4: 'y e-', 5: 'tadavoca .'}

    def broken(n, stop=False):
        return lines[n].endswith('.' if stop else '-')
    gap = sorted(lines)
    assert es.whole_words(gap, (1, 2), set(), broken) == (1, 3)
    assert es.whole_words(gap, (5, 5), set(), broken) == (4, 5)
    assert es.whole_words(gap, (1, 2), {3}, broken) == (1, 2)
    assert es.whole_words(gap, (1, 3), set(), broken) == (1, 3)


def test_a_unit_that_tells_its_neighbour_s_story_gets_its_second_half():
    """Vin IV.51: the end of its text had been paired with that of IV.52."""
    text = {1: ['a', 'b', 'c', 'd'], 2: ['e', 'f', 'g', 'h'], 3: ['x', 'y', 'z', 'w']}
    given = [(7, 1, 1, 4, 4)]
    assert es.grown([1, 2, 3], text, set(), given, 7, list('abcdefgh')) == (7, 1, 2, 8, 8)
    assert es.grown([1, 2, 3], text, set(), [*given, (8, 2, 3, 8, 5)], 7, list('abcdefgh')) == given[0]


def test_a_row_of_the_layer_holds_only_for_the_locator_it_was_made_for():
    table = [{'id': 'A 1', 'ke': {'ref': 'r', 'file': 'f.txt', 'lines': '3-5'}},
             {'id': 'A 2', 'ke': {'ref': 'r', 'file': 'f.txt', 'lines': '9-12'}},
             {'id': 'A 3', 'flags': ['ke:ausente', 'name-differs']}]
    layer = {'A 1': {'ke': {'antes': 'f.txt:3-5', 'ahora': 'f.txt:3-8'}},
             'A 2': {'ke': {'antes': 'f.txt:9-10', 'ahora': 'f.txt:9-14'}},
             'A 3': {'ke': {'antes': '', 'ahora': 'f.txt:13-14', 'ref': '(Kh) 1 2'}}}
    one, two, three = ut.lengthen(table, layer)
    assert one['ke'] == {'ref': 'r', 'file': 'f.txt', 'lines': '3-8'}
    assert two['ke']['lines'] == '9-12'
    assert three == {'id': 'A 3', 'flags': ['name-differs'], 'ke': {'file': 'f.txt', 'lines': '13-14', 'ref': '(Kh) 1 2'}}


@pytest.fixture(scope='module')
def tables():
    from foureditions.alignment import collate
    if not os.path.exists(collate.TABLE):
        pytest.skip('sin tabla de unidades')
    return ut.load(collate.TABLE, lengthened=False), ut.load(collate.TABLE)


def test_the_layer_keeps_the_table_s_lines_and_claims_no_neighbour_s(tables):
    def taken(table, e):
        by = collections.defaultdict(list)
        for u in table:
            if (u.get(e) or {}).get('lines') and 'quarantine' not in (u.get('flags') or ()):
                by[u[e]['file']].append((*es.edges(u[e]['lines']), u['id']))
        return {(f, a[2], b[2]) for f, r in by.items() for a, b in zip(sorted(r), sorted(r)[1:]) if b[0] <= a[1]}
    before, after = tables
    layer = ut.edges()
    changed = 0
    for old, new in zip(before, after):
        for e, cell in (layer.get(old['id']) or {}).items():
            changed += 1
            assert f"{new[e]['file']}:{new[e]['lines']}" == cell['ahora'], old['id']
            if cell['antes']:
                (a, b), (c, d) = es.edges(old[e]['lines']), es.edges(new[e]['lines'])
                assert c <= a and b <= d and (c, d) != (a, b), old['id']
            assert cell['propias'] >= es.SHARE * cell['palabras']
    assert changed == sum(map(len, layer.values())) > 400
    for e in es.EDITIONS:
        assert taken(after, e) <= taken(before, e)


def test_the_second_stanza_of_sn_1_5(tables):
    from foureditions.sources import ke
    row = next(u for u in tables[1] if u['id'] == 'SN 1.5')['ke']
    body = ke._body_of(f"{row['file']}:{row['lines']}")
    assert body.count('vuttari') == 2 and body.count('saṅgātito') == 2


def test_the_running_head_above_a_lengthened_unit_is_not_its_title():
    """Ja 169 began right under «dukanipāte dutiyo santhavavaggo»."""
    from foureditions.sources import ke
    if not os.path.exists(os.path.join(ke.CORPUS, '29-sn1.txt')):
        pytest.skip('sin Kᵉ')
    from foureditions.alignment import collate
    units = collate._units()
    row = units[collate.locate(units, 'Ja 169')]['ke']
    assert 'santhavavaggo' not in ke._body_of(f"{row['file']}:{row['lines']}")
