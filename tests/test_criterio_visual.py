#!/usr/bin/env python3
"""Criterion (a) tests: visual confusion.

Pairs are Jorge's closed set. Tests require reading differences in Romanized
text, exactly one replacement from that set, exclusion of particles and
single syllables, and the outlier edition's script belonging to the pair.
"""
from __future__ import annotations
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files

import foureditions.verification.visual_criterion as cv


def test_el_par_de_la_bjt_esta_en_las_dos_escrituras():
    p = cv.visual_pair('suvindhara', 'sucindhara')
    assert p == ('v', 'c', 'birmán+cingalés', 'suvindhara', 'sucindhara')
    assert cv.descarta('sucindhara', 'suvindhara', 'Ce') is not None
    assert cv.descarta('sucindhara', 'suvindhara', 'Be') is not None


def test_el_par_que_solo_tiene_el_birmano_no_vale_para_la_bjt():
    p = cv.visual_pair('sakā', 'satā')
    assert p == ('k', 't', 'birmán', 'sakā', 'satā')
    assert cv.descarta('sakā', 'satā', 'Be') is not None
    assert cv.descarta('sakā', 'satā', 'Ce') is None


def test_la_ptS_y_la_tailandesa_si_entran_y_la_ms_no():
    # PTS and Thai use the Burmese set (manuscript background);
    # Mahāsaṅgīti is reviewed and curated, so excluded
    assert cv.descarta('sucindhara', 'suvindhara', 'Ee') is not None
    assert cv.descarta('sucindhara', 'suvindhara', 'Se') is not None
    assert cv.descarta('sucindhara', 'suvindhara', 'Ms') is None
    assert cv.descarta('sakā', 'satā', 'Ee') is not None
    assert cv.descarta('sakā', 'satā', 'Se') is not None
    assert cv.descarta('sakā', 'satā', 'Ms') is None


def test_no_corre_para_particulas():
    assert cv.visual_pair('ca', 'va') is None
    assert cv.visual_pair('iti', 'eva') is None
    assert cv.visual_pair('te ca', 'teva') is None
    assert cv.descarta('ca', 'va', 'Ce') is None


def test_no_corre_para_palabras_de_una_silaba():
    assert cv.visual_pair('sa', 'ha') is None
    assert cv.descarta('sa', 'ha', 'Ce') is None


def test_solo_un_reemplazo_y_un_par_del_conjunto():
    # `i`/`a` is outside the set: no pair
    assert cv.visual_pair('suvindhara', 'suvandhara') is None
    assert cv.descarta('suvindhara', 'suvandhara', 'Ce') is None
    # two distinct words: not one pair
    assert cv.visual_pair('dvaṭṭhantarakappo chaḷabhijātiyo',
                         'dvaṭṭhantarakappā chaḷābhijātiyo') is None
    # one word with two replacements: also excluded
    assert cv.visual_pair('suvindhara', 'sucindharo') is None
    assert cv.descarta('suvindhara', 'sucindharo', 'Ce') is None


def test_la_insercion_o_el_borrado_no_es_un_reemplazo():
    assert cv.visual_pair('suvindhara', 'suvinddhara') is None
    assert cv.visual_pair('suvindhara', 'suvindhar') is None


def test_palabras_iguales_o_vacias():
    assert cv.visual_pair('suvindhara', 'suvindhara') is None
    assert cv.visual_pair('suvindhara', '') is None
    assert cv.visual_pair('', 'sucindhara') is None


def test_validas():
    assert cv.valid('suvindhara', 'sucindhara')
    assert cv.valid('sakā', 'satā')
    assert not cv.valid('te ca', 'teva')
    assert not cv.valid('ca', 'va')
    assert not cv.valid('sa', 'ha')
    assert cv.valid('suvindhara', 'suvindhara')


def test_el_conjunto_es_el_que_dio_jorge():
    # Jorge's list, including his additional `c`/`v` pair; nothing else
    assert cv.BASE == [('t', 'h'), ('p', 'v'), ('t', 'th'), ('dh', 'c'),
                       ('b', 'p'), ('m', 'dh'), ('s', 'h'), ('ñ', 'ā'),
                       ('ññ', 'ñ'), ('c', 'v')]
    assert cv.BURMESE == cv.BASE + [('k', 't')]
    assert cv.SINHALA == cv.BASE
    assert cv.HYPHEN == {'Be': 'birmán', 'Ee': 'birmán', 'Se': 'birmán',
                        'Ce': 'cingalés'}
    assert cv.EDITIONS == ('Be', 'Ee', 'Se', 'Ce', 'Ms')
