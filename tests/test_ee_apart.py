"""The PTS of the Yamaka and of the Cūḷaniddesa collated apart, and the way each work is collated
(docs/PLAN-patthana.md, phase 6)."""
import pytest

from foureditions.alignment import collate as co
from foureditions.alignment import ee_apart as ea
from foureditions.alignment import own_path
from foureditions.alignment import patthana_windows as pw
from foureditions.verification import patthana_verify as pv

UNITS = [*ea.PAGES, *(f'Nidd II {n}' for n in range(5, 24))]
SMALL = ('Yam I.1', 'Yam I.4', 'Yam II.1', 'Nidd II 5', 'Nidd II 23')


def item(word, kind='', shape='', elided=False):
    return ea.Item(word, 'Yam I 1', 1, 'Yam I 1', 1, kind, False, shape, elided)


def said(text):
    """Items of a line as the book prints it; the words with a stop are cut short."""
    return [item(ea.MARK, 'mark') if w == ea.MARK else
            item(w.rstrip('.'), 'cut', ea._shape(w)) if w.endswith('.') else item(w) for w in text.split()]


def notes(base, text):
    ws, short = ea.words(base.split(), said(text))
    return [(' '.join(base.split()[n.first:n.end]), n.reading or n.silence)
            for n in ea._aligned(tuple(base.split()), tuple(ws)).notes
            if not ea._unsaid(n, base.split()[n.first:n.end], short)]


def base_of(unit):
    units = co._units()
    i = co.locate(units, unit)
    return co._for_collation(co.pn.normalize('\n'.join(x.text for x in co._vri_span(units, i)), 'vri'))


# ─────────────────────────────────────────────── words cut short
@pytest.mark.parametrize('printed, whole', [('r.kh.', 'rūpakkhandho'), ('k.-mūlena', 'kusalamūlena'),
                                            ('cakkhāy.', 'cakkhāyatanaṃ'), ('°manind.', 'manindriyaṃ'), ('t.', 'tassa')])
def test_a_word_cut_short_goes_with_the_word_it_begins(printed, whole):
    x = item('x', 'cut', ea._shape(printed))
    assert ea._worth(ea.pm.fold(whole), x) > 0 > ea._worth(ea.pm.fold('nirujjhati'), x)


BASE = 'yassa rūpakkhandho uppajjati tassa vedanākkhandho uppajjatīti āmantā'


def test_a_word_cut_short_is_no_variant():
    assert notes(BASE, 'Y. r.kh. uppaj. t. v.kh. uppaj. ti āmantā'.lower()) == []


def test_beside_words_cut_short_the_rest_is_still_collated():
    assert notes(BASE, 'y. r.kh. uppaj. t. v.kh. nirujjhatīti āmantā') == [('uppajjatīti', 'nirujjhatīti')]
    assert notes(BASE, 'y. r.kh. uppaj. t. v.kh. uppaj. ti') == [('āmantā', 'om.')]


def test_what_a_mark_stands_for_is_an_abbreviation():
    assert notes(BASE, 'yassa rūpakkhandho …pe… āmantā') == [
        ('uppajjati tassa vedanākkhandho uppajjatīti', 'abbr.')]


def test_a_word_divided_by_an_apostrophe_is_the_word():
    base = 'yato bhavarāgānusayaṃ pajahatīti natthi'.split()
    its = [*said('yato bhavarāgānusayaṃ pajahatīti'), item('n', elided=True), item('atthi')]
    assert ea.words(base, its)[0] == [*base, '']


def test_the_words_added_go_to_the_reading_they_are_of():
    assert notes('mānānusayena sānusayo sveva puggalo dukkhāya vedanāya',
                 'mānānusayena sānusayo so va puggalo dukkhāya vedanāya') == [('sveva', 'so va')]


def test_a_sentence_left_out_and_a_label_of_the_base_are_no_omission():
    note = ea.pa.Note(0, ea.OMITTED + 1, '', 'om.', 0, 0)
    assert ea._unsaid(note, ['x'] * (ea.OMITTED + 1), frozenset())
    assert ea._unsaid(note._replace(end=1), ['dukamūlakaṃ'], frozenset())
    assert not ea._unsaid(note._replace(end=1), ['āmantā'], frozenset())


# ─────────────────────────────────────────────── the page
def test_the_page_is_read_without_the_editor():
    words = [x.word for x in ea.read('Yam I', 17, 18)]
    assert not {'repeated', 'each', 'invarible', 'substituted'} & set(words)
    assert words.count(ea.MARK) > 4 and any(w.startswith('āmantā') for w in words)


def test_the_answers_no_and_natthi_are_read():
    assert 'no' in [x.word.strip('.') for x in ea.read('Yam I', 50, 50)]
    its = ea.read('Yam I', 321, 321)
    assert any(a.elided and a.word == 'n' and b.word.startswith('atthi') for a, b in zip(its, its[1:]))


def test_a_list_in_two_columns_is_read_down_each():
    words = [x.word.strip('.') for x in ea.read('Yam I', 165, 165)]
    k = words.index('cakkhudhātu')
    assert words[k:k + 7] == ['cakkhudhātu', 'sotadhātu', 'ghānadhātu', 'jivhādhātu', 'kāyadhātu', 'rūpadhātu', 'saddadhātu']


def test_two_words_cut_short_together_are_two():
    assert ea._marked('t.t. avijj.').split() == ['t.', 't.', 'avijj.']
    assert 'cross' not in ea._marked('{cross}catuvokārā = V,18.14(=1137): Yo te') + ' '
    assert '18' not in ea._marked('= V,18.14(=1137): Yo te')


def test_the_mark_of_quotation_is_no_word_of_the_verse():
    verses = dict(ea.verses())
    assert not [n for n, v in verses.items() if len(v) > 1 and v[-1].word.strip('".') == 'ti']
    assert any(x.word == 'majjhe.]' for x in verses['1103'])             # its first line goes on in the next
    said = [item('jātijaran'), item('brūmī', shape=ea.QUOTED)]
    assert ea.words('jātijaran brūmi'.split(), said)[0] == ['jātijaran', 'brūmi']


def test_the_root_verses():
    verses = dict(ea.verses())
    assert len(ea.verses()) > 200
    assert ' '.join(x.word for x in verses['1035']).startswith('"yāni sotāni lokasmiṃ')
    assert 'pithiyyare."' in [x.word for x in verses['1035']]             # it goes on on the next page
    assert not any(any(c.isdigit() for c in x.word) for v in verses.values() for x in v)


# ─────────────────────────────────────────────── what goes with what
@pytest.mark.parametrize('unit', UNITS)
def test_the_cells_cover_the_base_in_order(unit):
    base = base_of(unit).split()
    cells, its = ea.cells(unit, base)
    assert cells[0][0] == 0 and cells[-1][1] == len(base)
    assert all(a[1] == b[0] for a, b in zip(cells, cells[1:]))
    printed = [c for c in cells if len(c) == 4]
    assert printed and all(a[3] <= b[2] for a, b in zip(printed, printed[1:]))
    assert all(c[2] < c[3] <= len(its) for c in printed)
    assert {c[2] for c in cells if len(c) == 3} <= {'abbr.', 'fuera'}


def test_other_texts_are_refused():
    base = base_of('Yam I.4').split()
    with pytest.raises(ea.ApartError):
        ea.cells('Yam I.4', [*base, 'ca'])


@pytest.mark.parametrize('unit', SMALL)
def test_the_notes_of_a_unit(unit):
    base = base_of(unit)
    got, words = ea.of_unit(unit, base), base.split()
    assert got.variants and got.agree
    for v in got.variants:
        n = len(v.base.split())
        assert words[v.position - n:v.position] == v.base.split()
        assert not v.abbreviate and (v.readings['Ee'] or n <= ea.OMITTED)
    assert set(got.agree) | set(got.quiet) == set(range(1, len(words) + 1))
    assert not set(got.agree) & set(got.quiet)
    assert len(got.levels) == len(got.variants)


def test_nothing_is_said_of_the_commentary():
    base = base_of('Nidd II 6')
    got = ea.of_unit('Nidd II 6', base)
    assert len(got.agree) < 60 < 900 < sum(x['Ee'] == 'fuera' for x in got.quiet.values())


# ─────────────────────────────────────────────── the way of each work
def test_which_way_each_unit_goes():
    assert own_path.whole('Paṭṭh I.1') and not own_path.whole('Yam I.1') and not own_path.whole('SN 1.1')
    for unit in UNITS:
        assert own_path.ee_apart(unit) and own_path.reads_ee(unit) and not own_path.covers(unit, 'Se')
    # the rows that repeat others, and are in no file, and the Mahāniddesa go the general way
    assert not any(own_path.ee_apart(u) for u in ('Nidd II 1', 'Nidd I 1', 'SN 56.11'))
    assert own_path.covers('Paṭṭh I.1', 'Se') and own_path.covers('Paṭṭh I.1', 'Ee')


def test_the_switch_goes_back(monkeypatch):
    monkeypatch.setattr(own_path, 'ON', False)
    assert not own_path.whole('Paṭṭh I.1') and not own_path.ee_apart('Yam I.1')
    assert own_path.second_file('Paṭṭh IV.1') is None and own_path.continues_in('abh03m10') == []


@pytest.mark.parametrize('unit', ['Paṭṭh I.1', 'Yam I.1', 'Nidd II 5'])
def test_a_note_is_worth_what_reaches_it(unit):
    from foureditions.apparatus.collated import THRESHOLD
    good, bad = (own_path.score({'Ee': n}, 'Ee', 'lectura', unit) for n in (pv.NEEDED, 1))
    assert good[0] >= THRESHOLD > bad[0] and not good[1] and bad[1]
    assert own_path.score({}, 'Ee', 'lectura', unit) == bad          # its proof was lost on the way
    assert own_path.score({'Ee': 1}, 'Ee', 'in full', unit)[0] is None
    # proved, a passage in full is reliable in the Paṭṭhāna, and in the other works it has no route
    assert own_path.score({'Ee': 3}, 'Ee', 'in full', unit) == (good if own_path.whole(unit) else (None, own_path.NO_ROUTE))


def test_a_joined_note_is_worth_its_least_proved_part():
    v = co.Variant(5, 'a b c', {'Ee': 'x', 'Se': 'y'}, {})
    got, = own_path.prove([v], {'Ee': [(3, 3, 3), (5, 5, 1)], 'Se': [(9, 9, 3)]})
    assert got.proof == {'Ee': 1}


# ─────────────────────────────────────────────── a unit in two files (decision D3)
def test_the_unit_that_goes_on_in_the_next_file():
    assert own_path.second_file('Paṭṭh IV.1')[0] == 'abh03m10'
    assert own_path.continues_in('abh03m10') == ['Paṭṭh IV.1'] and own_path.continues_in('abh03m9') == []
    assert all(own_path.second_file(u) is None for u in {s['unidad'] for s in pw.load()['secciones']} - {'Paṭṭh IV.1'})


def test_the_record_is_divided_where_the_file_ends():
    n = own_path.words_before('Paṭṭh IV.1', 'abh03m10')
    base = ['x'] * n + ['y'] * 10
    record = {'acta': {'lema_base': base, 'notas': [
        {'posicion': 5, 'lema': 'x x'}, {'posicion': n, 'lema': 'x'}, {'posicion': n + 2, 'lema': 'y y'}]}}
    (one, before), (two, elsewhere) = (own_path.part_of(record, 'Paṭṭh IV.1', f) for f in ('abh03m9', 'abh03m10'))
    assert (before, elsewhere) == (0, 2)
    assert set(one['acta']['lema_base']) == {'x'} and set(two['acta']['lema_base']) == {'y'}
    assert [x['posicion'] for x in one['acta']['notas']] == [5, n]
    assert [x['posicion'] for x in two['acta']['notas']] == [2]


# ─────────────────────────────────────────────── the address of a reading
@pytest.mark.parametrize('unit', ['Yam I.4', 'Yam II.1', 'Nidd II 23'])
def test_the_address_of_a_reading_is_its_word_in_the_page(unit):
    from foureditions.sources import raw_map
    letters = lambda w: ''.join(c for c in ea.pm.fold(w.lower()) if c.isalpha())
    told = [(v.readings['Ee'], v.address['Ee']) for v in ea.of_unit(unit, base_of(unit)).variants if v.address]
    assert len(told) > 20
    for reading, a in told:
        raw = raw_map.raw_span('Ee', a['start'], a['end'])
        assert raw is None or letters(raw)[:4] == letters(reading)[:4], (reading, raw, a)


def test_a_word_that_is_not_in_the_sheet_has_no_number():
    ref = 'Yam I 169'
    from foureditions.sources import raw_map
    sheet = raw_map.sheet('Ee', ref)[0]
    assert own_path.ordinals('Ee', ref, tuple(sheet)) == tuple(range(1, len(sheet) + 1))
    assert own_path.ordinals('Ee', ref, ('zzz', *sheet[4:7])) == (None, 5, 6, 7)
    assert own_path.address((ref, None), (ref, 3), 'literal') is None
    assert own_path.address((ref, 5), (ref, 3), 'literal') is None


def test_the_unit_in_two_files_is_known_without_the_sources(monkeypatch):
    from foureditions.alignment import patthana_windows as w
    monkeypatch.setattr(w, 'load', lambda *_: 1 / 0)
    assert own_path.second_file('Paṭṭh IV.1')[0] == 'abh03m10' and own_path.second_file('Paṭṭh I.1') is None


# ─────────────────────────────────────────────── what a note says of the PTS (R3, D4)
@pytest.mark.parametrize('unit', ['Yam I.4', 'Paṭṭh I.2', 'Nidd II 5'])
def test_a_word_cut_short_is_neither_reading_nor_omission_nor_agreement(unit):
    from foureditions.apparatus import unknown
    units = co._units()
    _, variants, _, _ = co.aparato(units, co.locate(units, unit))
    said = {(v.quiet or {}).get('Ee') for v in variants if 'Ee' not in v.readings}
    assert own_path.SHORT in said or unit.startswith('Nidd')
    assert 'abbr.' not in said and not any('Ee' in v.abbreviate for v in variants)
    assert any('Ee' in (v.proof or {}) for v in variants)
    value, _ = unknown.value_of({}, set(), {'cotejados': ['Ee'], 'callan': {'Ee': own_path.SHORT}}, {})
    assert value == 'Ee:abbreviated-passage'
    assert unknown.unreliable_of('Ee', 'abbreviated-passage', {}, '') is None        # no «Eᵉ absent» in the note
