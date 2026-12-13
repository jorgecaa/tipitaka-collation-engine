"""Phase 3 of the precision study: the comparator against the digital copy."""
import ast
import inspect

from foureditions.research.precision import copy_check as cc, matching as m


def _fake_file(monkeypatch, raw):
    monkeypatch.setitem(cc._FILES, 'sfake', (raw, [], *cc._plain(raw)))


def _note(n, lemma, clause):
    return (f'<note type="collation" n="{n}" q="0.99" Be="1.1" Se="1.1">{clause}'
            f'<app lemma="{lemma}" base-position="1"><rdg wit="Se" reading="x"/></app></note>')


def test_the_lemma_is_the_whole_app_lemma_located_before_the_note(monkeypatch):
    note = _note(7, 'dhammo uppajjati hetupaccayā', 'dhammo … hetupaccayā] Sᵉ absent')
    raw = ('<p>Naajjhattikañca <pb ed="T" n="6.0377" /> dhammaṃ paṭicca dhammo uppajjati '
           'hetupaccayā' + note + ' tīṇi. Hetuyā nava.</p><p><note>vl odāte</note>x</p>')
    _fake_file(monkeypatch, raw)
    c = {'archivo': 'sfake', '_ini': raw.index('<note type'), '_fin': raw.index('</note>') + 7}
    lemma, left, right = cc.site(c)
    assert lemma == 'dhammo uppajjati hetupaccayā'
    assert left == ['dhammaṃ', 'paṭicca'] and right == ['tīṇi.', 'Hetuyā']


def test_the_base_passes_through_the_module_notation(monkeypatch):
    note = _note(1, 'tīṇi saṅkhittaṃ', 'Cᵉ Sᵉ absent')
    raw = '<p>hetupaccayā… tīṇi (saṃkhittaṃ' + note + ' Hetuyā nava.</p>'
    _fake_file(monkeypatch, raw)
    c = {'archivo': 'sfake', '_ini': raw.index('<note'), '_fin': raw.index('</note>') + 7}
    lemma, left, right = cc.site(c)
    assert m.letters(lemma) == m.letters('tīṇi saṅkhittaṃ')
    assert m.letters(' '.join(left)) == 'hetupaccayā'


def test_an_unlocated_lemma_gives_no_lemma(monkeypatch):
    note = _note(1, 'something else', 'Sᵉ absent')
    raw = '<p>evaṃ me sutaṃ' + note + ' ekaṃ samayaṃ</p>'
    _fake_file(monkeypatch, raw)
    c = {'archivo': 'sfake', '_ini': raw.index('<note'), '_fin': raw.index('</note>') + 7}
    assert cc.site(c)[0] == ''


def test_content_by_category():
    c = {'clausula': 'Eᵉ Sᵉ insert ca', 'lectura': None}
    assert cc.content(c, m.ADDITION) == ('ca', '')
    assert cc.content({'clausula': 'Cᵉ absent'}, m.OMISSION) == ('', '')
    assert cc.content({'clausula': 'Eᵉ -vaṇṇaka-', 'lectura': None}, m.READING) == \
        (None, 'incomplete reading')
    assert cc.content({'clausula': 'Eᵉ -vaṇṇaka-', 'lectura': 'dantavaṇṇakapārutā'},
                      m.READING) == ('dantavaṇṇakapārutā', '')


def test_it_imports_nothing_of_the_collation_nor_the_verification():
    tree = ast.parse(inspect.getsource(cc))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or '')
    forbidden = ('verify', 'collate', 'colony', 'colmena', 'expansion', 'tex', 'calibration')
    assert not [n for n in names if any(f in n.split('.')[-1] for f in forbidden)], names


# ── by address (phase D of PLAN-direccion-por-palabra.md; matching.md §8)
def test_by_address_the_verdict_compares_letters_at_the_address():
    assert m.verdict_at(m.READING, 'dhammaṃ', 'dhamman', ['Dhamman,']) == (m.CONVENTION, 'notation only')
    assert m.verdict_at(m.READING, 'bhikkhu', 'bhikkhū', ['bhikkhū,']) == (m.MATCH, '')
    assert m.verdict_at(m.READING, 'bhikkhu', 'bhikkhū', ['bhikkhu']) == \
        (m.NO_MATCH, 'base reading at the address')
    assert m.verdict_at(m.READING, 'bhikkhu', 'bhikkhū', ['evaṃ']) == \
        (m.NO_MATCH, 'other text at the address')
    assert m.verdict_at(m.ADDITION, 'yato', 'yato ca', ['yato', 'ca']) == (m.MATCH, '')
    assert m.verdict_at(m.OMISSION, 'ca', '', None) == (m.NO_ADDRESS, 'omission')
    assert m.verdict_at(m.READING, 'a', 'b', None) == (m.OUTSIDE_PAGE, '')


def test_by_address_reads_the_sheet_words_at_the_address(monkeypatch):
    from foureditions.sources import raw_map
    sheets = {'p:1': ['a', 'b', 'c'], 'p:2': ['d', 'e']}
    monkeypatch.setattr(raw_map, 'sheet', lambda sig, ref: (sheets[ref], [], []) if ref in sheets else None)
    assert cc.words_at('Ee', 'p:1#2') == ['b']
    assert cc.words_at('Ee', 'p:1#2-3') == ['b', 'c']
    assert cc.words_at('Ee', 'p:1#3..p:2#1') == ['c', 'd']
    assert cc.words_at('Ee', 'p:1#4') is None
    assert cc.words_at('Ee', 'q:1#1') is None
