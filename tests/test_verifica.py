"""Tests of `verify.py` routes on small cases with known answers.
Large-scale measurements are in `calidad-aparato/mide_metodos.py`."""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import pytest

ve = pytest.importorskip('verifica')
pytest.importorskip('rapidfuzz')


def L(s):
    return [ve.letters(w) for w in s.split()]


# ------------------------------------------------ word tokenization
def test_las_palabras_de_dos_letras_no_se_pierden():
    """Collation removes `vi`, `ci`, `di` as apparent Roman numerals; this
    verifier must retain `vi vicceva`, formerly reduced to `vicceva` and
    falsely approving `vivicceva → vicceva` (`informe.md`, §18)."""
    assert ve.words('so vi vicceva kāmehi citte di') == \
        ['so', 'vi', 'vicceva', 'kāmehi', 'citte', 'di']


def test_la_marca_de_abreviacion_no_es_una_palabra():
    assert ve.words('cakkhuṃ udapādi …pe… āloko') == ['cakkhuṃ', 'udapādi', 'āloko']


# ------------------------------------------------ letters route
def test_letras_reconoce_una_lectura_por_sus_vecinas():
    anchor_chain = ve.letters('eso maggo khemā sovatthiko')
    assert ve.letter_route('lectura', 'maggo', 'khemo', 'khemā', 'sovatthiko', anchor_chain)
    assert not ve.letter_route('lectura', 'maggo', 'khemo', 'khemī', 'sovatthiko', anchor_chain)


def test_letras_una_omision_pide_las_dos_mitades():
    """Require absence after the preceding neighbor AND adjacency of both
    neighbors. Absence alone misclassifies alternative spellings as omission
    (7.6 % erroneous)."""
    omit = ve.letters('eso khemo sovatthiko')
    other_spelling = ve.letters('eso khemo magga sovatthiko')
    assert ve.letter_route('omisión', 'khemo', 'maggo', '', 'sovatthiko', omit)
    assert not ve.letter_route('omisión', 'khemo', 'maggo', '', 'sovatthiko',
                                other_spelling)


def test_letras_sirve_para_una_particula_que_sale_en_mas_sitios():
    """Jorge's idea: `ca` occurs anywhere; `hoti ca` plus the next word does not."""
    anchor_chain = ve.letters('sīlavā ca hoti bahussuto paññavā ca')
    assert ve.letter_route('omisión', 'hoti', 'ca', '', 'bahussuto', anchor_chain)


# ------------------------------------------------ order route
def test_orden_lee_la_repeticion_que_toca_y_no_otra():
    """Three formula occurrences, witness variant only in the second:
    similarity can select any occurrence; order pairs second with second."""
    B = L('tasmiṃ samaye hoti evampi sikkhā ekā tasmiṃ samaye hoti upekkhā ca '
          'tasmiṃ samaye hoti evaṃ me')
    T = L('tasmiṃ samaye hoti evampi sikkhā ekā tasmiṃ sāmaye hoti upekkhā ca '
          'tasmiṃ samaye hoti evaṃ me')
    assert ve.order_route(B, 7, 8, 'sāmaye', T) is True       # second
    assert ve.order_route(B, 1, 2, 'sāmaye', T) is False      # first
    assert ve.order_route(B, 12, 13, 'sāmaye', T) is False    # third


def test_orden_una_omision_y_una_que_no_lo_es():
    B = L('eso khemo maggo sovatthiko pītigamanīyo')
    assert ve.order_route(B, 2, 3, '', L('eso khemo sovatthiko pītigamanīyo')) is True
    assert ve.order_route(B, 2, 3, '', L('eso khemo maggo sovatthiko pītigamanīyo')) \
        is False


def test_orden_sin_vecinas_que_casen_no_decide():
    B = L('eso khemo maggo sovatthiko')
    assert ve.order_route(B, 2, 3, 'magga', L('aññaṃ kiñci natthi idha')) is None


# ------------------------------------------------ verdict
def _claim(kind='lectura'):
    return {'clase': kind, 'aparato': False}


@pytest.mark.parametrize('dicen, verdad', [
    ({'letras': True, 'orden': True, 'general': True}, True),
    ({'letras': True, 'orden': False, 'general': True}, True),
    ({'letras': False, 'orden': True, 'general': True}, True),
    ({'letras': True, 'orden': False, 'general': False}, False),
    ({'letras': False, 'orden': False, 'general': False}, False),
])
def test_verdad_es_dos_de_los_tres_caminos(monkeypatch, dicen, verdad):
    """Jorge's definition: at least two distinct methods yielding the same
    result. Any single method is insufficient."""
    monkeypatch.setattr(ve, 'caminos', lambda p: dicen)
    assert ve.verdict(_claim())[0] is verdad


def test_sin_con_que_reconstruirla_no_es_verdad(monkeypatch):
    monkeypatch.setattr(ve, 'caminos', lambda p: None)
    si, reason, _ = ve.verdict(_claim('omisión'))
    assert si is False and reason


# ── demonstrated neighbor (informe.md, §29)

def test_las_vecinas_demostradas_se_ponen_y_el_lema_no_se_toca():
    W = 'a b c d e f g'.split()
    # a reading left of lemma "d"
    assert ve.with_neighbors(W, 0, 7, 3, 4, [(2, 3, ['C'])]) == \
        (['a', 'b', 'C', 'd', 'e', 'f', 'g'], 3, 4)
    # omission on the left, two-word reading on the right
    assert ve.with_neighbors(W, 0, 7, 3, 4, [(2, 3, []), (4, 5, ['E1', 'E2'])]) == \
        (['a', 'b', 'd', 'E1', 'E2', 'f', 'g'], 2, 3)
    # additions adjoining either side of the lemma
    assert ve.with_neighbors(W, 0, 7, 3, 4, [(3, 3, ['X']), (4, 4, ['Y'])]) == \
        (['a', 'b', 'c', 'X', 'd', 'Y', 'e', 'f', 'g'], 4, 5)
    # never apply notes overlapping the lemma: check each note alone
    assert ve.with_neighbors(W, 0, 7, 3, 4, [(3, 4, ['NO'])]) == (W, 3, 4)


# ── subvariants: call location (informe.md, §31–§32)

def test_la_llamada_cae_en_el_lema_o_no():
    B = 'a b c d e f g'.split()
    T = 'a b c X e f g'.split()
    # lemma "d" mismatches, neighbors match: intervening word identifies its location
    assert ve._at_its_site(B, 3, 4, T, 3) is True
    assert ve._at_its_site(B, 3, 4, T, 5) is False
    # matching lemma requires the call on that word
    assert ve._at_its_site(B, 4, 5, T, 4) is True
    assert ve._at_its_site(B, 4, 5, T, 3) is False
    # without surrounding matches, location is unknown
    assert ve._at_its_site('p q r s t u v w x'.split(), 4, 5, T, 3) is None


def test_el_indice_de_la_llamada_se_ajusta_a_la_pagina():
    T = 'a b c d'.split()
    assert ve._adjust(T, 2, 'c') == 2
    assert ve._adjust(T, 3, 'c') == 2       # count shifted by one
    assert ve._adjust(T, 0, 'z') is None


# ── verdict in XML (informe.md, §35)

def test_agree_separa_la_concordancia_triple_de_la_doble():
    def af(ed, vl=False):
        return {'edicion': ed, 'aparato': vl}
    assert ve.concordant([(af('Ce'), True, 3), (af('Ee'), False, 1)]) == ('Ce', '')
    assert ve.concordant([(af('Se'), True, 2), (af('Ee'), True, 3)]) == ('Ee', 'Se')
    assert ve.concordant([(af('Ee'), False, 1)]) == ('', '')
    # subvariants are separate from printed readings; maximum concordance is double
    assert ve.concordant([(af('Ee'), False, 0), (af('Ee', True), True, 2)]) == ('', 'Ee-vl')
    # two same-class claims: include only if both pass, with the lower concordance
    assert ve.concordant([(af('Ee', True), True, 2), (af('Ee', True), False, 1)]) == ('', '')
    assert ve.concordant([(af('Ce'), True, 3), (af('Ce'), True, 2)]) == ('', 'Ce')


def test_agree_se_pone_detras_de_q_y_sustituye_a_proved():
    a = ' n="7" q="0.99" proved="Ce" Be="1.72" Ce="1.136"'
    b = ve.with_concordance(a, 'Ce', 'Ee')
    assert b == ' n="7" q="0.99" agree3="Ce" agree2="Ee" Be="1.72" Ce="1.136"'
    assert ve.with_concordance(b, '', '') == \
        ' n="7" q="0.99" agree3="" agree2="" Be="1.72" Ce="1.136"'
    assert ve.with_concordance(' n="9" Be="1.4"', '', 'Se') == \
        ' n="9" Be="1.4" agree3="" agree2="Se"'


def test_el_nivel_se_nombra_por_las_rutas():
    assert ve.level(True, 3) == 'triple'
    assert ve.level(True, 2) == 'doble'
    assert ve.level(False, 1) == 'simple'
    assert ve.level(False, 0) == 'ninguna'
    # `throughout` unsupported at other occurrences
    assert ve.level(False, 3) == 'triple en su sitio; no pasa'


# ── Jātaka PTS page (PLAN-kn-alineacion.md, phase 2)

def test_la_pagina_de_la_pts_del_jataka_son_sus_versos():
    import foureditions.apparatus.xml_notes as xml_notes
    import pts
    t = xml_notes.pts_page('Ja 335', '3.113')
    assert 'yattha gaṇhanti kuñjaran ti' in t['texto']
    # neither Fausbøll commentary nor GRETIL verse labels
    assert 'mahanto' not in t['texto'] and 'Ja_' not in t['texto']
    assert 'mahanto' in pts.text(pts.book('Ja III').book_no, 113, 113)
    # outside Jātaka, full page as before
    mn = xml_notes.pts_page('MN 1', '1.1')
    assert mn['texto'] == pts.text(pts.book('MN I').book_no, 1, 1)


def test_la_lectura_abreviada_se_verifica_entera(tmp_path, monkeypatch):
    """`<rdg>` stores complete readings under attribute sigla (`Ce`), not
    displayed sigla (`Cᵉ`); for readings only, since additions include
    the preceding word."""
    import foureditions.apparatus.xml_notes as xml_notes
    xml = ('<p><note type="collation-unit" status="collated" unit="Ud 1.1">Ud 1.1: 2 entries</note>'
           'ajapālanigrodhe<note type="collation" n="1" Ce="1.134">Cᵉ -nigrodhamūle'
           '<app lemma="ajapālanigrodhe" base-position="12">'
           '<rdg wit="Ce" reading="ajapālanigrodhamūle"/></app></note> '
           'revato<note type="collation" n="2" Ee="0.3">Eᵉ inserts āyasmā'
           '<app lemma="revato" base-position="42">'
           '<rdg wit="Ee" reading="revato āyasmā"/></app></note></p>')
    (tmp_path / 's0503m.mul.xml').write_text(xml, encoding='utf-16')
    monkeypatch.setattr(xml_notes, 'XML', str(tmp_path))
    reading, addition = xml_notes.population()
    assert reading['clase'] == 'lectura' and reading['lectura'] == 'ajapālanigrodhamūle'
    assert addition['clase'] != 'lectura' and addition['lectura'] is None


def test_marking_keeps_the_app_block_with_the_complete_reading(tmp_path, monkeypatch):
    """`mark` only changes the opening tag: the `<app>` with each witness's
    complete reading stays (it was dropped until 2026-11-12)."""
    from foureditions.apparatus import xml_notes
    note = ('<note type="collation" n="1" q="0.99" Be="1.1" Se="1.1">Sᵉ -vaṇṇaka-'
            '<app lemma="dantavaṇṇikapārutā" base-position="3">'
            '<rdg wit="Se" reading="dantavaṇṇakapārutā"/></app></note>')
    raw = ('<?xml version="1.0" encoding="UTF-16"?>\r\n<TEI><p>Rathiyāya gamissanti, '
           'dantavaṇṇikapārutā' + note + '.</p></TEI>\r\n')
    (tmp_path / 'sx.mul.xml').write_text(raw, encoding='utf-16', newline='')
    monkeypatch.setattr(xml_notes, 'XML', str(tmp_path))
    start = raw.replace('\r\n', '\n').index('<note')
    claim = {'archivo': 'sx', '_ini': start, 'edicion': 'Se', 'aparato': False}
    monkeypatch.setattr(ve, 'concordant', lambda lista: ('Se', ''))
    assert ve.mark([claim], [('VERDAD', None, ())]) == 1
    out = (tmp_path / 'sx.mul.xml').read_text(encoding='utf-16')
    assert '<rdg wit="Se" reading="dantavaṇṇakapārutā"/></app></note>' in out
    assert 'agree3="Se"' in out


# ------------------------------------------------ passages written out
def _on_a_page(monkeypatch, base, page, **claim):
    """A claim at the word before `¶` in `base`, checked on the text `page`."""
    from foureditions.verification import in_full
    before, after = base.split('¶')
    W = ve.words(before) + ve.words(after)
    monkeypatch.setattr(ve, '_page', lambda *a: (ve.letters(page), (), '', tuple(ve.words(page))))
    monkeypatch.setattr(ve, '_abbreviations', lambda file: (len(ve.words(before)),))
    monkeypatch.setattr(ve, 'tramo', lambda p: (W, p['_wi'] - 1, p['_wi']))
    monkeypatch.setattr(ve, '_file_letters', lambda file: tuple(ve.letters(w) for w in W))
    monkeypatch.setattr(in_full, 'page_words', lambda *a: in_full.words_of(page))
    return ve.Claim({'texto': '', 'aparato': False, 'edicion': 'Ce', 'nikaya': 'DN', 'archivo': 'x',
                     'unidad': 'x', 'referencias': {'Ce': '1.1'}, '_W': W, '_pie_vri': '',
                     '_wi': len(ve.words(before)), **claim})


BASE = 'tattha katamā bhavataṇhā yo bhavesu bhavachando ¶ bhavajjhosānaṃ ayaṃ vuccati bhavataṇhā'
PAGE = ('tattha katamā bhavataṇhā yo bhavesu bhavacchando bhavarāgo bhavanandī bhavasineho '
        'bhavajjhosānaṃ ayaṃ vuccati bhavataṇhā')


def test_a_marked_word_is_verified_with_its_passage_as_context(monkeypatch):
    """Dhs 1319: what follows the word on the page is the passage, not the VRI's next word. The
    passage holds the letters route only where the order places the word."""
    claim = dict(clase='lectura', clausula='Cᵉ bhavacchando', lectura='bhavacchando')
    monkeypatch.setattr(ve, 'check', lambda p, site=None: False)
    alone = _on_a_page(monkeypatch, BASE, PAGE, **claim)
    assert ve.caminos(alone) == {'letras': False, 'orden': True, 'general': False}
    with_it = _on_a_page(monkeypatch, BASE, PAGE, tras='bhavarāgo bhavanandī', **claim)
    assert ve.caminos(with_it)['letras'] and ve.verdict(with_it)[0]
    other = _on_a_page(monkeypatch, BASE, PAGE, tras='bhavanandī bhavarāgo', **claim)
    assert not ve.caminos(other)['letras']
    monkeypatch.setattr(ve, 'order_route', lambda *a: False)
    assert not ve.caminos(with_it)['letras']


@pytest.mark.parametrize('edition, full, page, passes', [
    ('Ce', 'partial', PAGE, True),
    ('Ce', 'true', PAGE, False),                    # no method for a whole passage
    ('Se', 'partial', PAGE, False),                 # nor for the other editions
    ('Ce', 'partial', BASE.replace('¶', ''), False)])
def test_in_full_in_part_is_verified_by_its_three_routes_in_ce(monkeypatch, edition, full, page, passes):
    p = _on_a_page(monkeypatch, BASE.replace('bhavachando', 'bhavacchando'),
                   page.replace('bhavachando', 'bhavacchando'), clase='in full',
                   clausula='Cᵉ bhavacchando bhavarāgo bhavanandī bhavasineho in full in part (3 words)',
                   lectura=None, pasaje={'reading': 'bhavacchando bhavarāgo bhavanandī bhavasineho', 'full': full, 'full-words': '3', 'full-from': 'x:1', 'full-to': 'x:1'})
    p['edicion'] = edition
    got = ve.verdict(p)
    assert got[0] is passes and (got[2] == 3 if passes else got[1])


def test_the_pages_of_a_passage_reach_its_claim():
    from foureditions.apparatus import xml_notes
    raw = ('<note type="collation-unit" status="collated" unit="DN 1"></note>'
           '<seg type="collation" n="1">bhavacchando</seg><note type="collation" n="1" Ce="1.1">'
           'Cᵉ bhavacchando bhavarāgo in full in part (1 word)<app lemma="bhavacchando">'
           '<rdg wit="Ce" reading="bhavacchando bhavarāgo" full="partial" full-words="1" '
           'full-from="dn-1:3" full-to="dn-1:3"/></app></note>')
    got, = xml_notes.population_of('s0101m.mul.xml', raw)
    assert got['clase'] == 'in full' and got['pasaje'] == {
        'reading': 'bhavacchando bhavarāgo', 'full': 'partial', 'full-words': '1', 'full-from': 'dn-1:3', 'full-to': 'dn-1:3'}
