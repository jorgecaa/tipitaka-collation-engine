"""What the coverage test counts as a place where a note is due (`measure_uncovered_sites`)."""
import os

import pytest

from foureditions.config.runtime import project_path
from foureditions.research.precision import measure_uncovered_sites as M

needs_dpd = pytest.mark.skipif(not os.path.exists(project_path('data', 'dpd', 'dpd.db')), reason='needs the DPD')


@needs_dpd
def test_the_new_style_owes_no_declared_abbreviation_in_the_patthana():
    assert M.outside('', 'saṅkhittaṃ', True) and M.outside('hetupaccayā', 'hetupaccayā saṅkhittaṃ', True)
    assert not M.outside('', 'saṅkhittaṃ')                       # elsewhere it is text
    assert not M.outside('hetupaccayā', 'ārammaṇapaccayā saṅkhittaṃ', True)
    assert not M.outside('hetupaccayā', '', True)
    assert M.outside('naadhipatiyā', 'nādhipatiyā') and not M.outside('avitakkaavicāro', 'avitakkavicāro')


def test_a_word_cut_short_is_a_mark():
    assert M._cut(['rūpiñ', 'ca', 'arū°', 'ca', '…pe…', 'dhammo'], {5}) == ['rūpiñca', '…', 'ca', '…', '…']


def test_words_added_between_two_paragraphs_are_compared():
    base, said = ['a', 'b'], ['x', 'a', 'b', 'y']
    assert M.blocks(base, said) == []
    assert M.blocks(base, said, edges=(False, True)) == [(0, 0, 0, 1)]


@pytest.mark.parametrize('unit', ['Yam I.4', 'Nidd II 23', 'Paṭṭh I.2'])
def test_the_pts_is_measured_where_it_prints(unit):
    from foureditions.alignment import collate as co
    units = co._units()
    base = co._for_collation(co.texts(units, co.locate(units, unit), {}, sheets={})['vri']).split()
    words, marks, sites = M.own_ee(unit, base)
    assert words and marks and sites and not any('°' in w or '…' in w for w in words)
    for i1, i2, j1, j2 in sites:
        assert 0 <= i1 <= i2 <= len(base) and 0 <= j1 <= j2 <= len(words)
        assert not any(j1 < m < j2 for m in marks)      # one at its end can be of the paragraph before


def test_the_titles_of_a_unit_in_two_files():
    from foureditions.alignment import patthana_windows as pw
    base = [w for s in pw.sections('Paṭṭh IV.1') for x in pw.text_of(s, 'vri').split() for w in M.marks_map(x)[0]]
    titles = M.title_words('Paṭṭh IV.1', base)
    assert len(titles) == len(base) and 100 < sum(titles) < len(base) / 5


def test_whole_units_are_shared_without_a_sample():
    rows = [{'class': c} for c in (*M.LOSS, M.LOSS[0], 'elisión')]
    got = M.share(7, rows)
    assert got['recall'] == .7 and sum(got['lost'].values()) == 3
