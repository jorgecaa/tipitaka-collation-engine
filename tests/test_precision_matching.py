"""Phase 2 of the precision study: the matching rule, on fabricated cases."""
import ast
import inspect

from foureditions.research.precision import matching as m


L, R = 'evaṃ me', 'sutaṃ ekaṃ'


def test_notation_is_folded():
    assert m.letters('Evaṁ, “me”') == m.letters('evaṃ me') == 'evaṃme'
    assert m.letters('dhātūnam evam') == m.letters('dhātūnaṃ evaṃ') == 'dhātūnamevaṃ'
    assert m.letters('evaṃ assa') == m.letters('evamassa')
    assert m.letters('sakaññeva') == m.letters('sakaṃyeva')
    assert m.letters('kho ’haṃ') == m.letters('khohaṃ')
    assert m.letters('carantī ti') == m.letters('carantīti')
    assert m.letters('gacchati …pe… gacchati') == m.letters('gacchati gacchati')
    assert m.letters('[bhagavā] 12') == 'bhagavā'


def test_spelling_is_not_folded():
    for a, b in [('upekkhā', 'upekhā'), ('sahabyataṃ', 'sahavyataṃ'), ('saṃgha', 'saṅgha'),
                 ('paṭhavī', 'pathavī'), ('nibbāna', 'nibbana')]:
        assert m.letters(a) != m.letters(b), (a, b)


def test_reading_match_no_match_and_no_site():
    window_claim = 'evaṃ me sutaṃ upekhā sutaṃ ekaṃ samayaṃ'
    window_base = 'evaṃ me upekkhā sutaṃ ekaṃ samayaṃ'
    assert m.verdict(m.READING, L, 'upekkhā', 'upekhā', R,
                     'evaṃ me upekhā sutaṃ ekaṃ')[0] == m.MATCH
    assert m.verdict(m.READING, L, 'upekkhā', 'upekhā', R, window_base)[0] == m.NO_MATCH
    v = m.verdict(m.READING, L, 'upekkhā', 'upekhā', R, window_claim)
    assert v[:2] == (m.NO_SITE, 'context absent')
    twice = 'evaṃ me upekhā sutaṃ ekaṃ, evaṃ me upekhā sutaṃ ekaṃ'
    assert m.verdict(m.READING, L, 'upekkhā', 'upekhā', R, twice)[:2] == (m.NO_SITE, 'context repeated')


def test_a_final_niggahita_does_not_depend_on_the_next_word():
    # `ekaṃ` before a vowel reads `ekam` once spaces go; the hypothesis must still match
    assert m.verdict(m.READING, L, 'upekkhā', 'upekhā', R,
                     'evaṃ me upekhā sutaṃ ekaṃ evaṃ')[0] == m.MATCH
    assert m.verdict(m.READING, 'evaṃ sutaṃ', 'upekkhā', 'upekhā', 'me',
                     'evaṃ sutaṃ upekhā me')[0] == m.MATCH


def test_omission():
    assert m.verdict(m.OMISSION, L, 'bhante', '', R, 'Evaṃ me sutaṃ ekaṃ')[0] == m.MATCH
    assert m.verdict(m.OMISSION, L, 'bhante', '', R, 'evaṃ me bhante sutaṃ ekaṃ')[0] == m.NO_MATCH


def test_addition():
    left, right = 'evaṃ me', 'ekaṃ samayaṃ'
    assert m.verdict(m.ADDITION, left, 'sutaṃ', 'bhante', right,
                     'evaṃ me sutaṃ bhante ekaṃ samayaṃ')[0] == m.MATCH
    assert m.verdict(m.ADDITION, left, 'sutaṃ', 'bhante', right,
                     'evaṃ me sutaṃ ekaṃ samayaṃ')[0] == m.NO_MATCH


def test_notation_only_is_e_conv_before_any_search():
    assert m.verdict(m.READING, L, 'dhātūnaṃ', 'dhātūnam', R, 'anything')[0] == m.CONVENTION
    assert m.verdict(m.OMISSION, L, '…pe…', '', R, 'anything')[0] == m.CONVENTION
    assert m.verdict(m.ADDITION, L, 'sutaṃ', '…pe…', R, 'anything')[0] == m.CONVENTION


def test_negative_control_shifted_three_words():
    # the claim is true at its site; asked three words later it must not match
    window = 'evaṃ me upekhā sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati'
    shifted_l, shifted_r = 'ekaṃ samayaṃ', 'sāvatthiyaṃ viharati'
    assert m.verdict(m.READING, shifted_l, 'bhagavā', 'upekhā', shifted_r, window)[0] != m.MATCH


def test_empty_window_and_no_context():
    assert m.verdict(m.READING, L, 'a', 'b', R, '')[:2] == (m.NO_SITE, 'empty window')
    assert m.verdict(m.READING, '', 'a', 'b', '', 'kaṭa')[:2] == (m.NO_SITE, 'no context')


def test_it_imports_nothing_of_the_collation_nor_the_verification():
    tree = ast.parse(inspect.getsource(m))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or '')
    forbidden = ('verify', 'collate', 'colony', 'colmena', 'expansion', 'tex', 'calibration')
    assert not [n for n in names if any(f in n for f in forbidden)], names
