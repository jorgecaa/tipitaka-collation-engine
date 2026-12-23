"""The last look at the edges (`alignment/bounds_settle.py`, docs/PLAN-localizacion.md phase 3b)."""
import pytest

from foureditions.alignment import bounds_settle as st
from test_bounds import _kept


def test_a_title_fits_the_unit_s_by_its_letters_and_its_number():
    assert st.fit(['samāpatti', 'sakkaccakārī', 'suttaṃ'], 'Samāpattimūlakasakkaccasuttaṃ') >= st.FIT
    assert st.fit(['dutiya', 'pācīnaninnasuttaṃ'], 'Tatiyapācīnaninnasuttaṃ') == 0.0
    assert st.fit(['upekkhā'], 'Pītisuttaṃ') < st.FIT


def test_pairs_count_only_words_running():
    assert st.pairs(['a', 'b', 'c', 'x'], ['a', 'b', 'c', 'y', 'x']) == 3


@pytest.mark.parametrize('uid, e, first, last', [
    # text of the unit's own that the cut left out (review of 2026-12-22)
    ('SN 48.55', 'pts', 'sāre seyyathāpi', 'yadidaṃ bodhāyāti'),
    ('SN 17.10', 'bjt', 'sagāthasuttaṃ sāvatthiyaṃ', 'verambena sagāthakanti'),
    ('SN 51.28', 'pts', 'ānando ekamantaṃ', 'iddhipādabhāvanāgāminī paṭipadāti'),
    ('SN 45.42-47', 'pts', 'saṃyojanam sace vo', 'brahmacariyam vussatīti'),
    # the neighbour's text, title or colophon that stayed in
    ('SN 34.15', 'pts', 'samāpattigocara sāvatthi', 'pavaro cāti'),
    ('SN 1.6', 'pts', 'jāgaram ekamantaṃ', 'pañcahi rajamādeti pañcahi parisujjhatīti'),
    ('AN 10.146', 'bjt', 'sukkamagga suttaṃ', None),
    ('AN 9.46', 'pts', 'sandiṭṭhiko dhammo', 'dhammoti āvuso vuccati'),
    ('Tha-ap 203', 'bjt', 'kaṇikārapupphiyattherāpadānaṃ kaṇikāraṃ', None),
    ('Tha-ap 393', 'pts', 'pilindavaccha nagare', 'pilindavacchattherassāpadānaṃ samattaṃ'),
    # and what the rules must not take: the unit's own opening
    ('AN 3.149', 'pts', 'tīhi bhikkhave dhammehi samannāgato', None),
    ('SN 48.28', 'pts', 'arahatā or buddho chayimāni', None),
    ('SN 25.2', 'bjt', None, 'niyato sambodhiparāyanoti'),
    # nor take another sutta's title for the unit's: its own words stay
    ('SN 56.89', 'pts', 'kukkuṭasūkara evameva', 'kukkuṭasūkarapaṭiggahaṇā appaṭiviratā'),
    # between titles that fit, the text with the unit's own words
    ('SN 56.76', 'pts', 'pharusam evameva', 'pharusāya vācāya appaṭiviratā'),
    ('SN 55.55', 'bjt', 'phalasuttaṃ cattārome', 'sotāpattiphalasacchikiriyāya saṃvattantīti'),
    ('SN 24.15', 'bjt', 'hoti tathāgata suttaṃ', None),
    # the vagga's own closing, with the next vagga after it
    ('Vin VIII.13', 'pts', None, 'parimaṇḍalavaggo paṭhamo'),
    ('Vin VIII.14', 'bjt', None, 'ujjagghikavaggo dutiyo'),
    # the colophon before goes out with its number, and a title in several words stays whole
    ('Tha-ap 243', 'pts', None, 'samattaṃ'),
    ('Thī-ap 32', 'pts', 'caturāsītiṃ brāhmaṇakaññā bhikkhunī sahassāni', None),
])
def test_the_edges_the_review_asked_for(uid, e, first, last):
    t = ' '.join(_kept(uid, e))
    assert first is None or t.startswith(first + ' ')
    assert last is None or t.endswith(' ' + last)


@pytest.mark.parametrize('test, end', [
    (['a', 'b', 'c', 'd', 'parimaṇḍalavaggo', 'paṭhamo', 'x', 'y'], 6),
    (['a', 'b', 'c', 'd', 'x', 'y', 'z', 'w'], 8),                      # not printed: nothing moves
    (['a', 'b', 'c', 'd', 'e'] + ['parimaṇḍalavaggo', 'paṭhamo'] * 2 + ['x', 'y'], 11),    # twice: not told
])
def test_the_end_goes_back_to_the_vagga_s_own_closing(test, end):
    base = ['a', 'b', 'c', 'parimaṇḍalavaggo', 'paṭhamo']
    assert st.past_own_vagga(base, test, 0, len(test)) == end


def test_the_number_of_a_vagga():
    from foureditions.alignment import bounds as B
    assert all(st.TENS.search(B.letters(w)) or B.is_ordinal(B.letters(w)) for w in
               ('catuttho', 'catubbīsatimo', 'ekūnatiṃsamo', 'catuttiṃso', 'ekacattārīso', 'aṭṭhacattālīso',
                'tepaññāso', 'chaṭṭamo'))
    assert not any(st.TENS.search(B.letters(w)) for w in ('upāli', 'tiṇamuṭṭhidāyaka', 'pilindavaccha'))


#: (unit, siglum) → what the note says at that place, or None where there is no note
@pytest.mark.parametrize('uid, sig, at', [
    ('AN 9.26', 'Ce', {31: 'cittaṃ paricitaṃ', 45: None, 47: 'atha kho', 109: None, 164: None}),
    ('SN 34.15', 'Ee', {46: ''}),
    ('SN 36.27', 'Ee', {26: 'atthagamaṃ ca', 31: None, 80: ''}),
    ('SN 51.5', 'Ee', {75: None, 76: 'abhipphādesuṃ', 93: ''}),
    ('SN 35.24', 'Ee', {34: None, 45: '', 52: ''}),
    ('SN 55.19', 'Ee', {10: None, 24: '', 84: ''}),
    # read against the pages, 2026-12-23
    ('Vibh I.17', 'Ee', {16: 'paṭibhāṇamado', 18: None, 19: 'anavaññattimado', 28: None, 32: None, 37: None,
                         42: None, 43: 'vijambhikā', 44: None, 47: 'cetaso līnattaṃ', 48: None, 92: None}),
    ('SN 2.29', 'Ee', {159: None, 160: 'asaṃsattho', 163: ''}),
])
def test_the_notes_set_by_hand_find_their_place(uid, sig, at):
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated as cl
    seen, report, run = {}, {}, co._note_exceptions

    def spy(out, base_words, unit, rep):
        got = run(out, base_words, unit, report)
        seen.update({v.position: v.readings[sig] for v in got if sig in v.readings})
        return got
    co._note_exceptions = spy
    try:
        cl.aparato(uid, review=False)
    finally:
        co._note_exceptions = run
    assert 'excepción de nota sin su sitio' not in report
    assert {k: seen.get(k) for k in at} == at


@pytest.mark.parametrize('uid, at', [
    # the unit begins with its own sentence, not with its last word (Sᵉ vol. 4, p. 298)
    ('Vin IV.115', {7: 'aññataro bhikkhu', 10: 'upagacchati'}),
    # the uddāna that closes the vagga is of the unit (Sᵉ vol. 33, p. 138)
    ('Tha-ap 502', {68: None, 69: 'naḷāgāri', 87: 'naḷamāli'}),
])
def test_the_thai_unit_has_all_its_lines(uid, at):
    from foureditions.alignment import collate as co
    units = co._units()
    vs = co.aparato(units, co.locate(units, uid))[1]
    seen = {v.position: v.readings['Se'] for v in vs if 'Se' in v.readings}
    assert {k: seen.get(k) for k in at} == at


@pytest.mark.parametrize('uid', ['SN 35.34', 'Vin VI.16', 'Vin VI.45'])
def test_the_pts_prints_only_a_skeleton_and_is_not_collated(uid):
    from foureditions.alignment import collate as co
    assert co.WINDOW_EXCEPTIONS[uid, 'pts'] == co.NOT_COLLATED


def test_the_pts_gives_its_own_chapter_and_not_the_one_before():
    # Vin II 24: ch. 29 («na upasampādeti»), not ch. 28, which says the same without «na»
    from foureditions.alignment import collate as co
    units = co._units()
    vs = co.aparato(units, co.locate(units, 'Vin VI.35'))[1]
    seen = [v.readings['Ee'] for v in vs if v.readings.get('Ee')]
    assert seen and not {'na', 'tattassa', 'gihidhajaṃ', 'bhikkhusikkhāya na'} & set(seen)
