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


def test_the_notes_are_found_as_the_first_test_finds_them():
    import random
    from foureditions.research.precision import measure_coverage_bound as cb
    rnd = random.Random(7)
    for _ in range(300):
        spans = [(a, a + rnd.randint(1, 4)) for a in (rnd.randint(0, 25) for _ in range(rnd.randint(0, 6)))]
        found, i1 = M.Spans(spans), rnd.randint(0, 28)
        i2 = i1 + rnd.randint(0, 3)
        assert bool(found.on(i1, i2)) == cb.covered((i1, i2), spans)
        assert found.near(i1, i2, 3) == any(a < i2 + 3 and b > i1 - 3 for a, b in spans)


def _unit(monkeypatch, notes, blocks, base, said, kept, titles=()):
    """`classify` of a unit made up. `notes`: `(after the last word, lemma, reading, None or why it is set aside)`."""
    monkeypatch.setattr(M, 'title_words', lambda uid, b: [k in titles for k in range(len(b))])
    acta = {'notas': [{'posicion': p, 'lema': lemma, 'testigos': {'Se': x}} for p, lemma, x, _ in notes]}
    side = {f'X 1|{k}': {'k': k, 'lecturas': {} if why else {'Se': {'lectura': x}},
                         'apartan': {'Se': {'que': {'lectura': x}, 'por': why}} if why else {}}
            for k, (_, _, x, why) in enumerate(notes)}
    data = acta, base, set(), True, {'Se': (said, set(), blocks)}
    rows, counts, _ = M.classify('X 1', '', side, kept, data)
    return counts['Se']['T'], [r['class'] for r in rows]


@needs_dpd
def test_the_new_style_is_measured_from_all_the_notes(monkeypatch):
    from foureditions.apparatus import collated
    base = ('w ' * 20).split() + ['titled', 'naaraṇo', 'dhammo', 'w'] + ('w ' * 20).split()
    said = ('w ' * 20).split() + ['nāraṇo', 'dhammā', 'w'] + ('w ' * 20).split()
    spelling, other = (22, 'naaraṇo', 'nāraṇo', None), (23, 'dhammo', 'dhammā', None)

    def run(notes, blocks, kept, titles=()):
        return _unit(monkeypatch, notes, blocks, base, said, kept, titles)

    # a spelling next to a word that is only a title: told in the full XML, not owed in the new style
    assert run([spelling], [(20, 22, 20, 21)], None) == (1, [])
    assert run([spelling], [(20, 22, 20, 21)], {}, (20,)) == (0, [])
    # next to a word that is no title and is missing: a loss beside the spelling
    assert run([spelling], [(20, 22, 20, 21)], {})[0] == 0 and run([spelling], [(20, 22, 20, 21)], {})[1]
    # another word: told if shown, lost if set aside in both
    assert run([other], [(22, 23, 21, 22)], {'X 1|0': {'Se'}}) == (1, [])
    assert run([other], [(22, 23, 21, 22)], {}) == (0, ['apartada por el filtro'])
    low = (*other[:3], 'puntaje 0.88, bajo el umbral 0.93')
    for kept in (None, {}):
        assert run([low], [(22, 23, 21, 22)], kept) == (0, ['apartada por el filtro'])
    # a title set aside, and the neighbour of a note removed, are not lost for being out of the new style
    title = (23, 'dhammo', 'dhammā', f'{collated.TITULO}: x')
    for kept in (None, {}):
        assert run([title], [(22, 23, 21, 22)], kept) == (0, [])
        assert run([spelling], [(23, 24, 22, 22)], kept) == (0, ['nota vecina'])


@needs_dpd
def test_a_word_missing_beside_a_spelling_is_counted():
    base = 'evaṃ naaraṇo dhammo hoti'.split()
    note = [(1, 2, 'naaraṇo', 'nāraṇo')]
    plain = [False] * 4
    assert not M.more_than(note, base, 'evaṃ nāraṇo dhammo hoti'.split(), (1, 2, 1, 2), plain)
    assert M.more_than(note, base, 'evaṃ nāraṇo hoti'.split(), (1, 3, 1, 2), plain)                # dhammo is missing
    assert M.more_than(note, base, 'evaṃ nāraṇo ca dhammo hoti'.split(), (1, 2, 1, 3), plain)      # ca is added
    assert not M.more_than(note, base, 'evaṃ nāraṇo hoti'.split(), (1, 3, 1, 2), [False, False, True, False])
    # another spelling, or a sandhi, that no note says is not owed either
    base = 'evaṃ naaraṇo gahīto ñāyamārādhessati hoti'.split()
    assert not M.more_than(note, base, 'evaṃ nāraṇo gahito ñāyaṃ ārādhessati hoti'.split(), (1, 4, 1, 5), [False] * 5)


@needs_dpd
@pytest.mark.parametrize('base, said, any_ending, is_cut', [
    ('uposathakammaṃ', 'uposatha', True, True), ('adhipatipaccayena paccayo', 'adhipati pacca', True, True),
    ('nogantho dhammo hetupaccayā noganthaṃ', 'no gantho hetu no ganthaṃ', True, True),
    ('nahetu', 'na hetu', True, False),
    ('āpatti', 'āp', False, True), ('bhuñjitabbaṃ', 'bh', False, True), ('etadavoca', 'etad', False, False),
    ('sukkavissaṭṭhiṃ pakkhappaṭicchannaṃ sohaṃ', 'sukk pakkhapaṭicchannaṃ so haṃ', False, True),
    ('tassāyaṃ', 'tass', False, False), ('uposathakammaṃ', 'uposatha', False, False)])
def test_words_cut_short_with_no_mark(base, said, any_ending, is_cut):
    assert M.cut_short(base.split(), said.split(), any_ending) is is_cut


@needs_dpd
def test_a_difference_the_notes_tell_with_another_cut_is_told():
    base = 'eka dve tayo samuṭṭhāti kāyato ca samuṭṭhāti na vācato pañca cha satta aṭṭha'.split()
    said = 'eka dve tayo samuṭṭhāti paṭhamapārājike pañca cha satta aṭṭha'.split()
    site = [{'i1': 4, 'i2': 9}]
    notes = [(3, 6, ''), (7, 9, 'paṭhamapārājike')]
    assert M.told_another_way(notes, base, said, site) == {0}
    assert M.told_another_way(notes[1:], base, said, site) == set()       # half of it is not told


@needs_dpd
def test_what_is_only_written_otherwise_is_nothing_missing():
    """A passage said twice, paired with its other copy: the notes give the edition's text but for `loko ti`."""
    base = 'sassato lokoti diṭṭhiyā abhiniveso asassato lokoti'.split()
    said = 'sassato loko ti diṭṭhiyā abhivineso asassato loko ti'.split()
    site, note = [{'i1': 1, 'i2': 2}], [(3, 4, 'abhivineso')]
    assert M.told_another_way(note, base, said, site, 'Ee') == {0}
    assert M.told_another_way([], base, said, site, 'Ee') == set()            # another word there, untold
    assert M.told_another_way(note, base, 'sassato diṭṭhiyā abhivineso asassato loko ti'.split(), site, 'Ee') == set()


def test_the_number_of_a_footnote_is_no_letter():
    assert M.without_note_numbers('bahu4 dinnaṃ 2tattha 12'.split()) == 'bahu dinnaṃ tattha 12'.split()


def test_the_headings_of_the_mahasangiti_are_not_missing():
    base = 'cittaṃ uppādetabbaṃ seyyathāpi cunda'.split()
    words = 'cittaṃ uppādetabbaṃ parikkamanapariyāya seyyathāpi cunda'.split()
    site, heading = [(2, 2, 2, 3)], [k == 2 for k in range(5)]
    assert M.but_labels(base, words, heading, site) == []
    assert M.but_labels(base, words, [False] * 5, site) == site               # a word added by the text
    assert M.but_labels(base, words, heading, [(2, 3, 2, 3)]) == [(2, 3, 2, 3)]     # the base's word is lacking all the same
    assert M.but_labels(base, words, heading, [(2, 3, 2, 4)]) == []


@needs_dpd
def test_what_the_notes_of_a_site_leave_untold():
    base = 'evaṃ dhammo ca puriso hoti'.split()
    note, plain = (1, 2, 'dhammo', 'dhammā', True, False), [False] * 5
    said, site = 'evaṃ dhammā itthī hoti'.split(), (1, 4, 1, 3)
    assert M.unsaid([note], base, said, site, plain, [site]) == [(2, 4, 2, 3)]
    assert M.unsaid([note, (2, 4, 'ca puriso', 'itthī', True, False)], base, said, site, plain, [site]) == []
    # words divided otherwise before the site do not move it
    said = 'e vaṃ dhammā itthī hoti'.split()
    assert M.unsaid([note], base, said, (1, 4, 2, 4), plain, [(1, 4, 2, 4)]) == [(2, 4, 3, 4)]
    # the rest of a passage in full, of which the note has the first words
    said, site = 'evaṃ dhammo ca eko dve tayo puriso hoti'.split(), (3, 3, 3, 6)
    full = (2, 3, 'ca', 'ca eko', True, True)
    assert M.unsaid([full], base, said, site, plain, [site]) == []
    assert M.unsaid([(*full[:5], False)], base, said, site, plain, [site]) == [(3, 3, 4, 6)]


@needs_dpd
def test_what_stays_missing_however_the_texts_are_paired(monkeypatch):
    base = 'paṭicca eko dhammo paṭicca eko dhammo hoti'.split()
    words = 'paṭicca eko dhammo paṭicca eko dhammā hoti'.split()
    monkeypatch.setitem(M._CELLS, ('X', 'Ce'), [(0, 7, 0, 7)])
    left = lambda notes, words, marks=frozenset(): [x[:4] for x in M.left_untold('X', 'Ce', notes, base, words, marks, [False] * 7)]
    assert left([], words) == [(5, 6, 'dhammo', 'dhammā')]
    assert left([(5, 6, 'dhammā')], words) == []
    monkeypatch.setitem(M._CELLS, ('X', 'Ce'), [(0, 7, 0, 3)])
    assert left([], 'paṭicca eko hoti'.split(), {2}) == []                        # abridged: nothing is missing
    assert [x[3] for x in left([], 'paṭicca dve hoti'.split(), {2})] == ['dve']   # beside a mark, a reading is one all the same


@needs_dpd
def test_a_mark_joined_to_a_word_stands_after_it():
    assert M.marks_map('pahīne kilese…pe… vikkhambhite') == (['pahīne', 'kilese', 'vikkhambhite'], {2})
    assert M.marks_map('pahīne …pe… kilese') == (['pahīne', 'kilese'], {1})


@needs_dpd
def test_the_fewest_differences():
    f = lambda a, b, marks=(), witness='': M.fewest_left(a.split(), b.split(), set(marks), [False] * len(a.split()), witness)
    assert f('hetusahajātanissayaatthiavigatanti ekaṃ', 'hetu sahajāta nissaya atthi avigatanti ekaṃ') == []
    assert f('eko khandho dve khandhe paṭicca dve khandhā khandhe paṭicca', 'eko dve dve khandhe paṭicca', (1, 2, 3)) == []
    assert f('khandhā ca', 'khandhe ca') == [(0, 1, 0, 1)]
    assert f('viriyaṃ ca', 'vīriyaṃ ca') == [(0, 1, 0, 1)]                         # the folding makes them alike; the style owes it


@pytest.mark.skipif(not os.path.exists(project_path('data', 'derived', 'foureditions.json')),
                    reason='needs the derived units table')
def test_ce_is_measured_in_its_window():
    """The pages of SN 47.16 begin with Bāhiya's sutta, which says nearly the same."""
    from foureditions.alignment import collate as co
    units, sheets = co._units(), {}
    text = co.texts(units, co.locate(units, 'SN 47.16'), {}, sheets=sheets)['bjt']
    words, marks = M.in_window(text, sheets)
    assert 'uttiya' in words and 'bāhiya' in M.marks_map(text)[0] and 'bāhiya' not in words
    assert all(0 <= m <= len(words) for m in marks)
