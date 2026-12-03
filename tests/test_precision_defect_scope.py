"""The scope counts of the defects phase 4 found (`research/precision/defect_scope.py`)."""
from foureditions.research.precision import defect_scope as d


def test_una_abreviatura_por_truncamiento_no_es_una_palabra_pali():
    assert d.truncated_words('dukkhasaccañca', 'dukkhas ca') == [('dukkhas', 'prefix')]
    assert d.truncated_words('kira āvuso', 'kir āvuso') == [('kir', 'elision')]
    assert d.truncated_words('dhammaṃ', 'dhamma') == []


def test_la_marca_pegada_se_separa_y_no_aporta_letras():
    s, starts, marks = d.tokens('phasso na sukhavedanīyo…pe… anārammaṇo')
    assert len(starts) == 4 and marks == [(3, starts[3])]


def test_el_sitio_se_ancla_en_el_contexto_unico_mas_corto():
    s, st, _ = d.tokens('ka kha ta tha ga gha ta tha ja jha')
    # two words to the left repeat; two to the right are unique: before them
    assert d.site_in(s, st, ['pa', 'ta', 'tha'], ['ja', 'jha']) == ('right', 8, 2)
    # without a right context, the left one widens to three words
    assert d.site_in(s, st, ['kha', 'ta', 'tha'], []) == ('left', 4, 3)


def test_el_testigo_que_lee_la_base_en_el_sitio_contradice_la_omision():
    s, st, _ = d.tokens('x paññāya cassa disvā ekacce āsavā parikkhīṇā honti')
    left, right = ['paññāya', 'cassa', 'disvā'], ['āsavā', 'parikkhīṇā', 'honti']
    side, i, _ = d.site_in(s, st, left, right)
    assert d.base_at_site(s, st, side, i, 'ekacce', left, right)
    s, st, _ = d.tokens('x paññāya cassa disvā āsavā parikkhīṇā honti')
    side, i, _ = d.site_in(s, st, left, right)
    assert not d.base_at_site(s, st, side, i, 'ekacce', left, right)


def test_lo_omitido_junto_al_sitio_aunque_cambie_la_cantidad_vocalica():
    s, st, _ = d.tokens('vipāko phasso na sukhavedanīyo …pe… anārammaṇo')
    assert d.lemma_near(s, st, 'left', 2, 'na sukhavedaniyo') == 'at~'


def test_el_tramo_entre_direcciones_dice_que_lee_el_testigo():
    left, right = ['paññāya', 'cassa', 'disvā'], ['āsavā', 'parikkhīṇā']
    words = 'cassa disvā ekacce āsavā parikkhīṇā honti'.split()
    assert d.bracket_verdict(words, 'ekacce', left, right) == 'reads the base'
    words = 'cassa disvā āsavā parikkhīṇā honti'.split()
    assert d.bracket_verdict(words, 'ekacce', left, right) == 'reads the claim'
    words = 'ekacce cassa disvā āsavā aparikkhīṇā'.split()
    assert d.bracket_verdict(words, 'ekacce', left, right) == 'lemma in bracket'
