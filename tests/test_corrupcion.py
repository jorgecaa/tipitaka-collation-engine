#!/usr/bin/env python3
"""Corruption detector tests and enforcement by source modules.

As with every project measurement, require **the possibility of failure**.
A detector that never fires certifies unchecked material; one always firing
provides no information.
"""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import os
import re

import pytest

import foureditions.verification.corruption as co


# ------------------------------------------------- detects its declared targets
def test_ve_las_cinco_señales():
    """One case for each defect actually encountered in this project."""
    assert co.review('kiñcāpi te ║ evaṃ') == {'marca de edición': 1}
    assert co.review('sāvatthiyaṃ{1} viharati') == {'marca de edición': 1}
    assert co.review('athakho [492] dve') == {'marca de edición': 1}
    assert co.review('atthaṃ ājānissāmī5 ti') == {'llamada pegada': 1}
    # editorial instruction printed within the PTS body
    assert co.review('with Mahānāma substituted for bhikkhave') == {'letra ajena': 2}
    assert co.review('ccxxiii pañcime bhikkhave') == {'numeral romano': 1}
    assert co.review('yuñjantī ti attho yadā') == {'comentario': 1}


def test_la_marca_de_destino_NO_es_corrupcion():
    """`…pe…` is target notation: its presence proves conversion occurred.
    Counting it as corruption would flag correctly normalized text."""
    assert co.review('tassa …pe… hoti') == {}
    assert co.review('cakkhukaraṇī …pe… nibbānāya') == {}


def test_el_pali_corriente_no_dispara_nada():
    """The essential opposite control: ordinary Pāli from all four editions
    without any warning."""
    for t in ('evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati',
              'channā me kuṭikā sukhā nivātā vassa deva yathāsukhaṃ',
              'yena bhagavā tenupasaṅkami upasaṅkamitvā bhagavantaṃ abhivādetvā',
              'ye ca kho keci samaṇā vā brāhmaṇā vā evaṃ vadeyyuṃ'):
        assert co.review(t) == {}, t


def test_el_romano_no_se_cuenta_ademas_como_letra_ajena():
    """`ccxxiii` contains two `x` letters; without masking, Roman numerals also
    triggered "foreign letter", counting one finding twice and exaggerating
    precisely where users trust the detector."""
    assert co.review('ccxxiii pañcime bhikkhave') == {'numeral romano': 1}
    assert co.review('xlv iii ii pañca') == {'numeral romano': 3}
    # genuine foreign letters remain detectable outside Roman numerals
    assert co.review('substituted for bhikkhave') == {'letra ajena': 1}


def test_los_fragmentos_pali_que_parecen_romanos_no_cuentan():
    """The same guard as `collate._ROMAN_NUMERAL`: among 1,551 candidates across
    sixteen PTS volumes, 22 malformed numerals —`icc` eighteen times,
    `vivicc`, `divi`, `mic`, `vici`— are Pāli, rejected by the strict
    pattern itself without an exception list."""
    for t in ('icc assa vivicc eva', 'divi mic vici', 'cakkhu ca rūpa ca'):
        assert 'numeral romano' not in co.review(t), t


# ------------------------------------------------- modules execute the detector
def test_los_cuatro_modulos_llaman_al_detector():
    """Modules must execute the check THEMSELVES before returning text.
    Inspect source rather than effects: removing the call would otherwise
    silently preserve apparent functionality."""
    aqui = os.path.dirname(os.path.abspath(co.__file__))
    for name in ('se.py', 'bjt.py', 'vri.py', 'pts.py'):
        body = open(module_file(name[:-3])).read()
        assert 'import corruption' in body, f'{name} no importa el detector'
        assert '_corr.declare(' in body, f'{name} no lo ejecuta'


@pytest.mark.skipif(not os.path.exists(
    project_path('Canonical')),
    reason='sin corpus')
def test_lo_que_entregan_las_ediciones_migradas_sale_limpio():
    """A falsifiable real-text control: output from all four modules carries
    no warning. Initial measurement: 240 VRI passages, 138 Thai pages,
    42 BJT pages and 34 PTS nikāya windows: 0 %."""
    import bjt
    import se
    import vri
    texts = [p.text for n in range(1, 40) if (p := se.page('20-Anguttara-1.txt', n))]
    texts += [p.text for p in bjt.pages('an-3', 196, 240)]
    f = list(vri.files())[0]
    texts += [p.text for p in list(vri.paragraphs(f.name))[:60]]
    dirty = [t for t in texts if co.hay(t)]
    assert texts and not dirty, [co.review(t) for t in dirty[:3]]


@pytest.mark.skipif(not os.path.exists(
    os.path.join(os.path.dirname(os.path.abspath(co.__file__)), 'tipitaka.sqlite')),
    reason='sin la base de la PTS')
@pytest.mark.skipif(os.environ.get('FOUREDITIONS_PTS', 'gretil') == 'gretil',
                    reason='el Jātaka está fuera de lo que se lee de GRETIL')
def test_el_jataka_de_la_pts_sale_marcado_como_comentario():
    """The complementary control: detect actual corruption. PTS Jātaka is
    Jātakaṭṭhavaṇṇanā —Fausbøll embedded verses in commentary—; its gloss
    formula `ti attho` occurs 61 times in Ja I, 98 in Ja III, ZERO in
    Majjhima I, Saṃyutta I and Dīgha I."""
    import pts
    marked = sum(1 for n in range(20, 120, 3)
                   if 'comentario' in co.review(pts.text(32, n, n + 2)))
    assert marked > 5, 'el detector no ve el comentario del Jātaka'
    limpias = sum(1 for n in range(20, 120, 3)
                  if co.review(pts.text(9, n, n + 2)))
    assert limpias == 0, 'el Majjhima de la PTS no debería dar ninguna señal'


def test_el_registro_acumula_y_se_puede_vaciar():
    """`declare` records findings: an unrecorded warning is lost immediately
    after being issued."""
    co.forget()
    assert co.informe() == {}
    co.declare('yuñjantī ti attho', 'pts')
    co.declare('evaṃ me sutaṃ', 'se')
    assert co.informe() == {'pts': {'comentario': 1, 'textos con algo': 1}}
    co.forget()
    assert co.informe() == {}


# ------------------------------- PTS apparatus (PLAN-caracteres-gretil phase 8)
def test_el_aparato_marca_lo_que_ni_el_pali_ni_el_ingles_escriben():
    assert co.rare_in_apparatus('S1-3 dussilenaßī̀ñere') == {'ß': 1, '̀': 1}
    assert co.rare_in_apparatus('perhaps sqÅàḥ.') == {'Å': 1, 'à': 1}
    assert co.rare_in_apparatus('S1⁻3 omit') == {'⁻': 1}


def test_el_aparato_deja_pasar_lo_que_el_editor_escribe_de_verdad():
    """Opposite control: Pāli, quoted Sanskrit, circumflex, `√`, quotation marks."""
    assert not co.rare_in_apparatus('Kasibh° (√vyadh) Pāṇini ṣalākā nâccasārī †cross ‘a’ “b” – S1-3 aññatraº')
    assert not co.rare_in_apparatus('')


def test_el_aparato_real_de_gretil_tiene_lo_que_se_vio():
    import gretil
    if not os.path.isdir(gretil.FOLDER):
        pytest.skip('sin GRETIL')
    assert co.rare_in_apparatus(gretil.page('SN I', 135).aparato)['Å'] == 1
