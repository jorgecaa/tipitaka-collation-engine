"""Automatic unit bounds (docs/PLAN-alineador-de-limites.md)."""
import random

import pytest

from foureditions.alignment import bounds as b


def test_the_c_kernel_gives_what_the_python_reference_gives():
    fast = pytest.importorskip('foureditions.accelerators.bounds_fast')
    rnd = random.Random(3)
    for _ in range(2000):
        h = [rnd.choice(b'abcd') for _ in range(rnd.randint(0, 25))]
        w = [rnd.choice(b'abcd') for _ in range(rnd.randint(0, 60))]
        g = rnd.randint(0, len(w))
        assert tuple(fast.semiglobal(h, w, g)) == b.semiglobal_py(h, w, g)


def test_the_alignment_finds_the_base_in_the_witness_and_prefers_the_nearest():
    h, _ = b.coded(['evaṃ', 'me', 'sutaṃ'])
    w, owner = b.coded(['ti', 'evaṃ', 'me', 'sutaṃ', 'x', 'evaṃ', 'me', 'sutaṃ'])
    cost, s, _ = b.semiglobal_py(h, w, 0)
    assert cost == 0 and owner[s] == 1
    cost, s, _ = b.semiglobal_py(h, w, len(w))
    assert cost == 0 and owner[s] == 5


def test_words_left_out_are_taken_back_in_another_form():
    # SN 1.2, Eᵉ: «nimokkho. sāvatthiyaṃ» for «nimokkhasuttaṃ sāvatthinidānaṃ»
    assert b.taken_back(['nimokkhasuttaṃ', 'sāvatthinidānaṃ'],
                        ['ti', 'nimokkho.', 'sāvatthiyaṃ']) == 2
    # AN 3.112, Eᵉ: the PTS prints no title; the words before are the sutta before
    assert b.taken_back(['paṭhamanidānasuttaṃ'], ['bhaddikā', 'kālakiriyā', 'ti']) == 0


def _edges(uid: str, e: str):
    from foureditions.alignment import collate as co
    from foureditions.sources import pts
    if not pts.source_available():
        pytest.skip('needs the PTS source')
    units = co._units()
    got = {}
    old, flag, prepared = co.bounded, co.AUTO_BOUNDS, co.CE_WINDOWS

    def spy(base_txt, t, ed, report=None, u=None):
        r = old(base_txt, t, ed, report, u)
        got[ed] = r.split()
        return r

    class Stop(Exception):
        pass

    def stop(*a, **k):
        raise Stop
    co.bounded, co.AUTO_BOUNDS = spy, True
    co.CE_WINDOWS = False               # the prepared windows of Cᵉ do not go through this rule
    abbr = co.abbreviate_after
    co.abbreviate_after = stop
    try:
        sheets = {}
        txt = co.texts(units, co.locate(units, uid), {}, sheets)
        try:
            co.variantes({k: v for k, v in txt.items() if k != 'ms'}, {}, sheets)
        except Stop:
            pass
    finally:
        co.bounded, co.AUTO_BOUNDS, co.abbreviate_after, co.CE_WINDOWS = old, flag, abbr, prepared
    return [str(x) for x in got[e]]


def test_mn_13_in_the_pts_starts_at_its_opening_and_ends_at_its_colophon():
    t = _edges('MN 13', 'pts')
    assert t[:3] == ['evaṃ', 'me', 'sutaṃ']
    assert t[-2:] == ['mahādukkhakkhandhasuttaṃ', 'tatiyaṃ']


def test_an_3_112_leaves_the_sutta_before_out():
    for e in ('pts', 'bjt'):
        t = _edges('AN 3.112', e)
        assert t[0] == 'tīṇimāni', e


def test_feer_s_title_in_another_form_stays():
    assert _edges('SN 1.2', 'pts')[:2] == ['nimokkho', 'sāvatthiyaṃ']


def test_a_closing_ordinal_does_not_take_the_next_sutta_s_opening():
    # AN 6.19, Eᵉ: «navamaṃ» was aligned on «ekaṃ samayaṃ» of AN 6.20
    assert _edges('AN 6.19', 'pts')[-2:] == ['bhikkhave', 'sikkhitabbanti']


def test_the_next_milinda_title_in_the_base_does_not_take_the_next_question():
    # Mil 3.7.9: the VRI base ends with «… navamo dīghaṭṭhipañho»; the PTS goes on «rājā āha»
    assert _edges('Mil 3.7.9', 'pts')[-1] == 'nāgasenāti'


def test_a_formula_the_unit_repeats_from_the_one_before_is_kept():
    # AN 10.57, Eᵉ: the window opens on the unit; its opening is AN 10.56's closing formula
    assert _edges('AN 10.57', 'pts')[:3] == ['dasayimā', 'bhikkhave', 'saññā']


def test_the_title_of_the_thera_before_stays_with_the_thera_before():
    # Thag 1.22, Cᵉ: the BJT prints each title after the verses
    t = _edges('Thag 1.22', 'bjt')
    assert t[0] == 'nīlā' and t[-1] == 'cittakattheragāthā'
    assert _edges('Thag 1.22', 'pts')[0] == 'nīlā'


def test_a_witness_s_first_word_goes_to_its_own_row_not_the_title_s():
    from foureditions.alignment import collate as co
    rows = [['nandasuttaṃ', 'evam'], ['evaṃ', ''], ['me sutaṃ', 'me sutaṃ']]
    co._uncross_at_edges(rows, 0, ['Be', 'Ee'])
    assert rows[0][1] == '' and rows[1][1] == 'evam'
    rows = [['', 'koṇḍañño'], ['koṇḍaññasuttaṃ', ''], ['ekaṃ', 'ekaṃ']]
    co._uncross_at_edges(rows, 0, ['Be', 'Ee'])
    assert rows[0][1] == '' and rows[1][1] == 'koṇḍañño'


def test_a_keyword_between_marks_goes_to_the_word_it_resumes():
    # Tha-ap 439, Eᵉ: «kilesā …pe… sāgataṃ …pe…»; «sāgataṃ» was set against «jhāpitā mayhaṃ»
    from foureditions.alignment import collate as co
    T = lambda s: co.Text(s.split())
    rows = [[T('phalaṃ kilesā'), T('phalaṃ kilesā')], [T('jhāpitā mayhaṃ'), T('sāgataṃ')],
            [T('viharāmi anāsavo svāgataṃ vata me āsi'), T('')], [T('kataṃ'), T('')]]
    marks = [['Ee', 1, rows[0], 2], ['Ee', 1, rows[1], 1]]
    co._resume_after_mark(rows, 0, marks, set(), {})
    got = [(str(f[0]), str(f[1])) for f in rows]
    assert got == [('phalaṃ kilesā', 'phalaṃ kilesā'), ('jhāpitā mayhaṃ', ''),
                   ('viharāmi anāsavo', ''), ('svāgataṃ', 'sāgataṃ'),
                   ('vata me āsi', ''), ('kataṃ', '')]
    assert marks[1][2] is rows[3]


def test_the_edges_set_by_hand_apply_and_only_on_their_words():
    assert _edges('SN 11.11', 'pts')[-2:] == ['sappuriso', 'itīti']
    assert _edges('AN 4.234', 'pts')[-1] == 'paveditāni'
    assert _edges('AN 4.90', 'bjt')[0] == 'khandhasuttaṃ'
    words = ['a', 'b', 'c']
    assert b.by_exception(words, 0, 3, 'SN 11.11', 'Ee') == (0, 3, 'sin efecto')
    assert b.by_exception(words, 0, 3, 'MN 1', 'Ee') == (0, 3, None)


def test_the_next_unit_s_title_in_another_form():
    from foureditions.alignment import collate as co
    assert co._next_title('kappinasuttaṃ', 'Mahākappinasuttaṃ')          # SN 54.6, Cᵉ
    assert not co._next_title('sikkhāpadaṃ', 'Paṭhamasenāsanasikkhāpadaṃ')  # Vin II.43, Cᵉ
    assert not co._next_title('kammantikathā', 'Kammakathā')              # Kv I.84
    assert not co._next_title('padumavaggo', 'Padumajātakaṃ')             # Ja 260
    assert not co._next_title('saddhivihārikena', 'Saddhivihārikavattakathā')  # Vin VII.50, Sᵉ


def test_the_reading_before_a_surplus_is_kept():
    from foureditions.alignment import collate as co
    assert str(co._surplus_reading('pāpuṇeti', 'pāpuṇāti yasmiṃ bhikkhave samaye rājāno', True)) \
        == 'pāpuṇāti'                                                      # AN 4.69, Eᵉ
    assert co._surplus_reading('navamaṃ', 'yasmiṃ bhikkhave samaye rājāno', True) is None


def test_a_divided_closing_before_a_surplus_is_kept():
    from foureditions.alignment import collate as co
    got = co._surplus_reading('visālakkhivimānaṃ', 'visālakkhī vimānaṃ pāricchattakavimānavatthu '
                              'pāricchattake koviḷāre ramaṇīye manorame dibbamālaṃ ganthamānā', True)
    assert str(got) == 'visālakkhī vimānaṃ'                                # Vv 37, Cᵉ
def test_a_cut_takes_no_text_of_the_unit_s_own():
    # SN 40.10, Cᵉ: the groups of six hundred to eighty thousand devatās repeat the first one's text
    base = 'a b c d e a b c d f g h'.split()
    none = lambda n: []
    assert b.takes_own(base, 'a b c d f'.split(), 'a b c d e'.split(), none, 1)
    # the unit after has it, and what goes holds it once: it is that unit's
    assert not b.takes_own(base, 'a b c d f'.split(), 'a b c d e'.split(),
                           lambda n: 'a b c d f'.split() if n == 1 else [], 1)
    # ...twice: one is this unit's (SN 45.69, Eᵉ)
    assert b.takes_own(base, 'a b c d f a b c d f'.split(), 'a b c d e'.split(),
                       lambda n: 'a b c d f'.split() if n == 1 else [], 1)


@pytest.mark.parametrize('uid, e, first, last, least', [
    ('DN 7', 'bjt', None, ['jāliyasuttaṃ', 'niṭṭhitaṃ'], 386),
    ('SN 40.10', 'bjt', ['sakkasuttaṃ', 'ekaṃ', 'samayaṃ'], ['phoṭṭhabbehīti'], 1999),
    ('SN 45.42-47', 'pts', ['anusayam', 'sace'], None, 140),
    ('AN 7.81', 'bjt', ['tatiyavinayadharasobhanasuttaṃ'], ['vinayadharo', 'sobhatīti'], 40)])
def test_the_texts_the_bounds_took_away_stay(uid, e, first, last, least):
    t = _edges(uid, e)
    assert len(t) >= least
    assert first is None or t[:len(first)] == first
    assert last is None or t[-len(last):] == last


def test_a_passage_that_comes_back_further_on_and_one_the_next_sutta_opens_with():
    # as it enters the collation: the cut at a title comes after the bounds
    from foureditions.alignment import collate as co
    from foureditions.research.precision.measure_auto_bounds import texts_kept
    t = texts_kept(co, co.locate(co._units(), 'SN 45.69'))['Ee']['on']
    assert 'yonisomanasikārasampannassetam' in t and len(t) < 300
    t = _edges('AN 10.199', 'pts')                      # «…na sevitabbo ‖ …puggalo sevitabbo»
    assert t[0] == 'dasahi' and 'paṭivirato' in t


def test_an_edge_found_in_two_places_is_the_one_the_anchors_point_to():
    # AN 7.81, Cᵉ: with the closing ordinal, a word of the next sutta; without it, the unit's own end
    assert b.fewest([(0.04, 0, 39), (0.0, 1, 95), (0.0, 2, 96)], 94)[2] == 95
    # AN 3.112, Eᵉ: the same place with one word more, nothing left out
    assert b.fewest([(0.04, 0, 94), (0.0, 1, 95)], 94)[1] == 0


def test_an_opening_shared_out_among_several_suttas_comes_with_the_unit():
    assert _edges('AN 5.248', 'pts')[:3] == ['pañcime', 'bhikkhave', 'ādīnavā']


def _kept(uid: str, e: str) -> list:
    """The witness as it enters the collation with the bounds on, after the cut at a title."""
    from foureditions.alignment import collate as co
    from foureditions.research.precision.measure_auto_bounds import texts_kept
    return texts_kept(co, co.locate(co._units(), uid))[{'pts': 'Ee', 'bjt': 'Ce'}[e]]['on']


@pytest.mark.parametrize('uid, e, first, last', [
    # the seven texts the bounds cut in the whole corpus, and MN 16
    ('Vin VI.64', 'bjt', 'tikāpattimānattaṃ so parivutthaparivāso', None),
    ('SN 17.31', 'pts', 'chindi sāvatthi dāruṇo', None),
    ('SN 34.16', 'bjt', None, 'na samādhismiṃ abhinīhārakusalo'),
    ('SN 34.17', 'bjt', None, 'na samādhismiṃ sakkaccakārī'),
    ('SN 40.11', 'bjt', 'nandanasuttāni atha kho nandano', None),
    ('Thag 1.40', 'pts', 'sattiyā viya omaṭṭho', None),
    ('Pv 17', 'pts', 'maṭṭakuṇḍalīpetavatthu see', None),
    ('MN 16', 'bjt', 'cetokhilasuttaṃ evaṃ me sutaṃ', None),
    # the place, the title in several words, the signature, the closing formula, the last colophon
    ('AN 3.76', 'bjt', 'sāvatthinidānaṃ atha kho', None),
    ('SN 45.151', 'pts', 'nāgo himavantam bhikkhave', None),
    ('Vin II.75', 'bjt', 'dutiya rahonisajjasikkhāpadaṃ', None),
    ('Thag 1.68', 'pts', None, 'ekuddāniyo thero'),
    ('Thag 1.47', 'bjt', None, 'gāthaṃ abhāsitthāti ujjayattheragāthā'),
    ('MN 152', 'pts', None, 'uparipaṇṇāsaṃ sammataṃ'),
    ('Kv I.156', 'pts', 'a atthi gabbhaseyyāya arahattappattīti', None)])
def test_the_edition_s_own_title_place_and_closing_stay(uid, e, first, last):
    t = ' '.join(_kept(uid, e))
    assert first is None or t.startswith(first + ' ')
    assert last is None or t.endswith(' ' + last)


@pytest.mark.parametrize('uid, e, first, last', [
    ('SN 12.41', 'pts', 'pañcaverabhayā sāvatthiyaṃ', None),           # not «pañcamo», the vagga's
    # nor the colophon before it, nor the vagga's title, which the VRI does not print (phase 3b)
    ('Tha-ap 103', 'bjt', 'bhikkhādāyakattherāpadānaṃ', None),
    ('AN 5.95', 'bjt', None, 'akuppaṃ paṭivijjhatīti'),                 # nor «dutiyaakuppasuttaṃ»
    ('SN 27.10', 'bjt', None, 'kilesa saṃyuttaṃ niṭṭhitaṃ'),
    ('Vin VI.103', 'bjt', None, 'adhikaraṇañceva kiccañca'),
    ('Tha-ap 3', 'pts', None, 'samattaṃ')])                             # nor «mahāmoggallāna»
def test_the_neighbour_s_title_does_not_come_with_them(uid, e, first, last):
    t = ' '.join(_kept(uid, e))
    assert first is None or t.startswith(first + ' ')
    assert last is None or t.endswith(' ' + last)


@pytest.mark.parametrize('uid, e, last', [
    ('AN 5.79', 'pts', None),                       # «navamaṃ» was read «pañcimāni»
    ('AN 3.106', 'pts', 'viharantīti'),             # «ye ‖ hi keci bhikkhave»
    ('Ud 2.9', 'pts', 'duratikkamāti'),             # «evam me ‖ sutaṃ»
    ('Vv 39', 'bjt', 'mañjeṭṭhaka vimānaṃ'),
    ('SN 47.2', 'pts', 'anusāsanīti'),
    ('AN 5.253', 'pts', 'upaṭṭhāpetabboti'),        # the last anchor lies past the end
    ('Tha-ap 13', 'pts', 'samattaṃ'),               # «ekatthambhika», the next title shortened
    ('SN 6.9', 'pts', 'pāpakanti'),                 # «kokāliko sāvatthi», with its place
    ('Thag 1.83', 'bjt', 'abhāsitthāti sīhattheragāthā'),       # the unit's own: it stays
    ('AN 4.121', 'pts', 'cattāri bhayāni')])        # its own close, much like the next one's opening
def test_an_end_takes_no_word_of_the_next_unit_s_opening(uid, e, last):
    t = ' '.join(_kept(uid, e))
    assert not t.endswith('pañcimāni')
    assert last is None or t.endswith(last)
