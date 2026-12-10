"""The Pāli word judge rebuilt in this repository (`alignment/pali_verdict.py`, 2026-12-10)."""
import os

import pytest

from foureditions.alignment import pali_verdict as pv


def test_la_notacion_pts_lee_la_nasal_final_como_niggahita():
    assert pv.normal('addakkhim', 'pts') == 'addakkhiṃ'
    assert pv.normal('ahitañ', 'pts') == 'ahitaṃ'
    assert pv.normal('addakkhim', 'vri') == 'addakkhim'
    assert pv.normal('Saṁsāra') == 'saṃsāra'


def test_la_nasal_fuera_de_su_clase_no_es_pali():
    kinds = [r.kind for r in pv.phonotactic_faults('saṇkhārakando')]
    assert kinds == ['nasal-class']
    assert pv.phonotactic_faults('saṅkhārakkhandho') == []
    assert pv.phonotactic_faults('kaṇhā') == []          # ṇ before h is written


def test_otras_faltas_de_grafia():
    assert [r.kind for r in pv.phonotactic_faults('xyz')] == ['letter']
    assert 'aspirate-doubled' in [r.kind for r in pv.phonotactic_faults('dukhkha')]
    assert 'final-consonant' in [r.kind for r in pv.phonotactic_faults('addakkhim')]
    assert 'initial-geminate' in [r.kind for r in pv.phonotactic_faults('kkhandha')]


def test_la_nasal_se_escribe_de_dos_modos():
    assert 'saṅkhāra' in pv.nasal_alternates('saṃkhāra')
    assert 'saṃkhāra' in pv.nasal_alternates('saṅkhāra')
    assert pv.nasal_fixed('saṇkhāra') == 'saṅkhāra'


_DB = pv.dpd_db_path()
needs_dpd = pytest.mark.skipif(not (os.path.isfile(_DB) and os.path.getsize(_DB)),
                               reason=f'no DPD database at {_DB}')


@pytest.fixture(scope='module')
def judge():
    return pv.PaliVerdict(corpus_path='')       # DPD only: the index is not needed here


@needs_dpd
@pytest.mark.parametrize('form, basis', [
    ('addakkhim', 'known'),            # the PTS's final m
    ('ahitañ', 'known'),               # the PTS's final ñ
    ('sacchikatvā', 'known'),
    ('saṃkhāra', 'variant'),           # the nasal written as niggahīta
    ('saṇkhārakando', 'not_pali'),
    ('nappajānati', 'possible'),       # a DPD stem with another paradigm's ending
    ('sachikatvā', 'no_word'),
    ('vepulassa', 'no_word'),
])
def test_bases(judge, form, basis):
    v = judge.check(form, with_compound=True, notation='pts')
    assert v.basis == basis
    assert v.is_pali == (basis in pv.PALI_BASES)


@needs_dpd
def test_las_correcciones_proponen_la_grafia_conocida(judge):
    assert judge.check('sachikatvā').corrections[0] == 'sacchikatvā'
    assert 'tāvatiṃsānaṃ' in judge.check('tāvaṭiṃsānaṃ').corrections
    assert judge.check('sacchikatvā').corrections == ()      # Pāli: nothing to correct


@needs_dpd
def test_judge_pts_guarda_el_registro_de_siempre():
    from foureditions.alignment import judge_pts
    r = judge_pts.judge(['sachikatvā'])['sachikatvā']
    assert set(r) == {'es_pali', 'base', 'motivos', 'correcciones'}
    assert r['base'] == 'no_word' and r['es_pali'] is False
