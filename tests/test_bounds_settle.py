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
    seen, silent, report, run = {}, set(), {}, co._note_exceptions

    def spy(out, base_words, unit, rep):
        got = run(out, base_words, unit, report)
        seen.update({v.position: v.readings[sig] for v in got if sig in v.readings})
        # a silence may be told in one note with the words around it (SN 55.19, 2026-12-27)
        silent.update(p for v in got if v.readings.get(sig) == ''
                      for p in range(v.position - len(v.base.split()) + 1, v.position + 1))
        return got
    co._note_exceptions = spy
    try:
        cl.aparato(uid, review=False)
    finally:
        co._note_exceptions = run
    assert 'excepción de nota sin su sitio' not in report
    assert {k: '' if x == '' and k in silent else seen.get(k) for k, x in at.items()} == at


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


#: the Vinaya's, 2026-12-23: a reference to another chapter, or one sentence for several units
ONLY_A_REFERENCE = '''
IV.133 IV.134 IV.135 IV.136 V.102 V.103 V.104 V.105 V.106 V.115 V.116 V.117 V.118 V.119 VI.9 VI.10
VI.11 VI.17 VI.24 VI.27 VI.30 VI.31 VI.32 VI.37 VI.38 VI.39 VI.40 VI.41 VI.44 VI.46 VI.48
'''.split()


@pytest.mark.parametrize('uid', ['SN 35.34', 'Vin VI.16', 'Vin VI.45'] + ['Vin ' + n for n in ONLY_A_REFERENCE])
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


#: (unit, edition, the first words of its own text, the last): the Vinaya read unit by unit, 2026-12-23.
#: The window began or ended inside a neighbour that says nearly the same.
VINAYA_EDGES = [
    ('Vin II.121', 'pts', '. tena samayena', 'ti. 2 navamaṃ.'),
    ('Vin II.128', 'pts', 'tena samayena …pe…', '19.20 ujjhaggikavaggo dutiyo.'),
    ('Vin II.129', 'pts', 'tena samayena …pe…', '30 khambhakatavaggo tatiyo.'),
    ('Vin II.133', 'pts', 'tena samayena …pe…', 'sekhiyā dhammā niṭṭhitā.'),
    ('Vin III.22', 'pts', 'tena samayena buddho', '…pe… ādikammikāyā ti.'),
    ('Vin III.23', 'pts', 'tena samayena buddho', '…pe… ādikammikāyā ti.'),
    ('Vin III.64', 'pts', 'tena samayena buddho', '…pe… ādikammikāyā ti.'),
    ('Vin III.76', 'pts', 'tena samayena buddho', '2 cittāgāravaggo pañcamo.'),
    ('Vin III.93', 'pts', 'tena samayena buddho', 'ummattikāya, ādikammikāyā ti.'),
    ('Vin III.98', 'pts', 'tena samayena buddho', 'ummattikāya, ādikammikāyā ti.'),
    ('Vin III.101', 'pts', 'tena samayena buddho', 'ummattikāya, ādikammikāyā ti.'),
    ('Vin III.109', 'pts', 'tena samayena buddho', '2 kumāribhūtavaggo aṭṭhamo.'),
    ('Vin III.114', 'pts', 'tena samayena buddho', 'ummattikāya, ādikammikāyā ti.'),
    ('Vin III.115', 'pts', 'tena samayena buddho', 'ummattikāya, ādikammikāyā ti.'),
    ('Vin III.117', 'pts', 'tena samayena buddho', 'ummattikāya, ādikammikāyā ti.'),
    ('Vin IV.25', 'pts', 'chahi bhikkhave aṅgehi', 'ti. 14 upasampādetabbachakkaṃ'),
    ('Vin IV.96', 'pts', 'idha pana bhikkhave', '3 vaggāvaggasaññinopannarasakaṃ niṭṭhitaṃ.'),
    ('Vin IV.99', 'pts', '31 idha pana', '32 pañcasattatikaṃ niṭṭhitaṃ.'),
    ('Vin IV.101', 'pts', 'idha pana bhikkhave', 'āpatti thullaccayassa. 9'),
    ('Vin IV.102', 'pts', 'idha pana bhikkhave', '…pe… anāpatti. 13'),
    ('Vin IV.103', 'pts', '34 no bhikkhave', 'aññatra antarāyā. 4'),
    ('Vin IV.104', 'pts', 'gantabbo bhikkhave tadah', 'gantun ti. 5'),
    ('Vin IV.112', 'pts', 'tena kho pana', '…pe… vassacchedassa. 4'),
    ('Vin IV.113', 'pts', 'idha pana bhikkhave', 'garuko …pe… vassacchedassa.'),
    ('Vin IV.119', 'pts', 'atha kho bhikkhūnaṃ', 'sikkhitabban ti. 2'),
    ('Vin IV.123', 'pts', 'tena kho pana', 'kātabbo ti. 1'),
    ('Vin IV.124', 'pts', 'tena kho pana', 'bhikkhave bhikkhunā …pe…'),
    ('Vin IV.125', 'pts', 'paṭikarissatīti vatvā pavāretabbaṃ,', '6 paṭhamabhāṇavāraṃ niṭṭhitaṃ.'),
    ('Vin IV.126', 'pts', 'tena kho pana', 'anāpattipannarasakaṃ niṭṭhitaṃ. 7'),
    ('Vin IV.127', 'pts', 'idha pana bhikkhave', 'vaggāvaggasaññinopannarasakaṃ niṭṭhitaṃ. 8'),
    ('Vin IV.130', 'pts', 'idha pana bhikkhave', '11 pañcasattatikaṃ niṭṭhitaṃ.'),
    ('Vin IV.132', 'pts', 'idha pana bhikkhave', 'āgantukānaṃ pannaraso …pe…'),
    ('Vin IV.140', 'pts', 'idha pana bhikkhave', 'saṅgho pavāreyyā ti.'),
    ('Vin V.4', 'pts', 'tena kho pana', 'āpatti dukkaṭassā ti.'),
    ('Vin V.43', 'pts', 'bhikkhu atthatakaṭhino vippakatacīvaraṃ', '4 ādāyachakkaṃ niṭṭhitaṃ.'),
    ('Vin V.44', 'pts', 'bhikkhu atthatakaṭhino vippakatacīvaraṃ', '1 5 samādāyachakkaṃ.'),
    ('Vin V.46', 'pts', 'bhikkhu atthatakaṭhino cīvaraṃ', 'samādāyapakkamanavārasadisaṃ evaṃ vitthāretabbaṃ'),
    ('Vin V.47', 'pts', '--…pe…-- bhikkhu atthatakaṭhino', '7 ādāyabhāṇavāraṃ niṭṭhitaṃ.'),
    ('Vin V.48', 'pts', 'bhikkhu atthatakaṭhino cīvarāsāya', '8 anāsādoḷasakaṃ niṭṭhitaṃ.'),
    ('Vin V.50', 'pts', 'bhikkhu atthatakaṭhino kenacid', '10 karaṇīyadoḷasakaṃ niṭṭhitaṃ.'),
    ('Vin V.51', 'pts', 'bhikkhu atthatakaṭhino disaṅgamiko', '11 apacinanavakaṃ niṭṭhitaṃ.'),
    ('Vin V.93', 'pts', 'idha pana bhikkhave', 'dhammapaṭirūpakena vaggā. 5'),
    ('Vin V.95', 'pts', '6 idha pana', 'cakkaṃ kātabbaṃ. 7'),
    ('Vin V.97', 'pts', '8 idha pana', 'cakkaṃ kātabbaṃ. 9'),
    ('Vin V.98', 'pts', 'idha pana bhikkhave', 'cakkaṃ kātabbaṃ. 10'),
    ('Vin V.100', 'pts', '11 idha pana', 'dhammapaṭirūpakena vaggā. 13'),
    ('Vin V.101', 'pts', 'idha pana bhikkhave', 'kammassa paṭippassaddhiṃ yācati'),
    ('Vin V.107', 'pts', '14 idha pana', 'tattha bhikkhū dhammavādino.'),
    ('Vin V.108', 'pts', '16 idha pana', 'vārā saṅkhittā. 17'),
    ('Vin V.109', 'pts', 'idha pana bhikkhave', 'pañca vārā saṅkhittā.'),
    ('Vin V.110', 'pts', 'idha pana bhikkhave', 'pañca vārā saṅkhittā.'),
    ('Vin V.113', 'pts', 'idha pana bhikkhave', 'pañca vārā saṅkhittā.'),
    ('Vin V.114', 'pts', '18 idha pana', 'tattha bhikkhū dhammavādino.'),
    ('Vin V.120', 'pts', 'pāpikāya diṭṭhiyā appaṭinissagge', 'va osadhan ti.'),
    ('Vin VI.2', 'pts', 'tīhi bhikkhave aṅgehi', 'adhammakammadvādasakaṃ niṭṭhitaṃ. 2'),
    ('Vin VI.3', 'pts', 'tīhi bhikkhave aṅgehi', 'dhammakammadvādasakaṃ niṭṭhitaṃ. 3'),
    ('Vin VI.4', 'pts', 'tīhi bhikkhave aṅgehi', 'ākaṅkhamānachakkaṃ niṭṭhitaṃ. 4'),
    ('Vin VI.14', 'pts', 'pañcahi bhikkhave …pe…', 'nissayakammaṃ niṭṭhitaṃ dutiyaṃ.'),
    ('Vin VI.18', 'pts', 'tīhi bhikkhave aṅgehi', 'kareyya. 2 14'),
    ('Vin VI.20', 'pts', '1 pañcahi bhikkhave', 'na paṭippassambhetabbaṃ: upasampādeti'),
    ('Vin VI.21', 'pts', '…pe… na bhikkhūhi', 'pabbājaniyakammaṃ niṭṭhitaṃ tatiyaṃ.'),
    ('Vin VI.28', 'pts', '…pe… na bhikkhūhi', 'paṭisāraṇiyakammaṃ niṭṭhitaṃ catutthaṃ.'),
    ('Vin VI.34', 'pts', '1 pañcahi bhikkhave', 'tecattārīsakaṃ niṭṭhitaṃ. 28'),
    ('Vin VI.36', 'pts', 'tena samayena buddho', 'āpattiṃ paṭikātuṃ …pe…'),
    ('Vin VI.42', 'pts', 'evam etaṃ dhārayāmīti.', 'ukkhepaniyakammaṃ niṭṭhitaṃ chaṭṭhaṃ.'),
    ('Vin VI.43', 'pts', 'tena samayena buddho', 'asambhogaṃ saṅghenā ti.'),
    ('Vin VI.47', 'pts', '33 atha kho', 'appaṭinissagge ukkhepaniyakammaṃ paṭippassambhetu.'),
    ('Vin VI.49', 'pts', '1 pañcahi bhikkhave', 'sesakammaṃ vijāniyā ti.'),
    ('Vin VI.51', 'pts', 'tena kho pana', 'karaṇīyan ti. 1'),
    ('Vin VI.53', 'pts', '5 tena kho', 'mānattan ti. 1'),
    ('Vin VI.54', 'pts', '8 tena kho', 'kammā samāsamā ti.'),
    ('Vin VI.61', 'pts', '5 tena kho', 'etaṃ dhārayāmīti. 1'),
    ('Vin VI.63', 'pts', '7 so parivutthaparivāso', 'etaṃ dhārayāmīti. 3'),
    ('Vin VI.67', 'pts', '11 so ciṇṇamānatto', '…pe… dhārayāmīti. 3'),
    ('Vin VI.68', 'pts', '12 tena kho', 'etaṃ dhārayāmīti. 1'),
    ('Vin VI.70', 'pts', 'evañ ca pana', '…pe… dhārayāmīti. 3'),
    ('Vin VI.72', 'pts', '1 15 so', '…pe… dhārayāmīti. 1'),
    ('Vin VI.78', 'pts', 'tena kho pana', 'māsā parivasitabbā. 4'),
    ('Vin VI.87', 'pts', '34 idha pana', 'mūlāvisuddhanavakaṃ niṭṭhitaṃ. 35'),
    ('Vin VI.88', 'pts', 'idha pana bhikkhave', 'avisuddho tāhi āpattīhi.'),
    ('Vin VI.89', 'pts', '1 idha pana', 'vācanā saddhammaṭṭhitiyā ti.'),
    ('Vin VI.91', 'pts', 'adhammavādī puggalo dhammavādiṃ', 'kaṇhapakkhanavakaṃ niṭṭhitaṃ. 2'),
    ('Vin VI.92', 'pts', 'dhammavādī puggalo adhammavādiṃ', 'sukkapakkhanavakaṃ niṭṭhitaṃ. 3'),
    ('Vin VI.100', 'pts', '2 tīhi bhikkhave', 'saṅgho tassapāpiyyasikākammaṃ kareyya.'),
    ('Vin VI.105', 'pts', '18 tehi ce', 'ukkoṭanakaṃ pācittiyaṃ. 23'),
    ('Vin VII.7', 'pts', 'tena kho pana', 'pāniyasarāvakan ti. 7'),
    ('Vin VII.8', 'pts', 'tena kho pana', '…pe… cīvararajjun ti.'),
    ('Vin VII.26', 'pts', 'tena kho pana', '…pe… dhārayāmīti. 2'),
    ('Vin VII.27', 'pts', 'tena kho pana', 'pi dātabban ti.'),
    ('Vin VII.38', 'pts', 'atha kho devadatto', 'dukkhassa pāpuṇe ti.'),
    ('Vin VII.41', 'pts', 'tena kho pana', 'bhikkhūhi vattitabban ti.'),
    ('Vin VIII.5', 'pts', 'bhūtagāmapātabyatāya pācittiyaṃ …pe…', '20 bhūtagāmavaggo dutiyo.'),
    ('Vin VIII.14', 'pts', 'anād. p. ujjhaggikāya', '19.20 ujjhaggikavaggo dutiyo.'),
    ('Vin VIII.15', 'pts', 'anād. p. khambhakatena', '30 khambhakatavaggo tatiyo.'),
    ('Vin VIII.26', 'pts', 'taduttariṃ āvasathapiṇḍaṃ bhuñjanto', '40 bhojanavaggo catuttho.'),
    ('Vin VIII.33', 'pts', 'anād. paṭ. ujjhaggikāya', '19.20 ujjhaggikavaggo dutiyo.'),
    ('Vin VIII.40', 'pts', 'rattandhakāre appadīpe purisena', '20 rattandhakāravaggo dutiyo.'),
    ('Vin VIII.41', 'pts', 'naggā nhāyantiyā pācittiyaṃ', '30 nhānavaggo tatiyo.'),
    ('Vin VIII.45', 'pts', 'gabbhiniṃ vuṭṭhāpentiyā pācittiyaṃ', '70 gabbhinīvaggo sattamo.'),
    ('Vin VIII.46', 'pts', 'ūnavīsativassaṃ kumāribhūtaṃ vuṭṭhāpentiyā', '83 kumāribhūtavaggo aṭṭhamo.'),
    ('Vin VIII.47', 'pts', 'chattupāhanaṃ dhārentiyā pācittiyaṃ', 'nissaggiyā pācittiyā niṭṭhitā.'),
    ('Vin VIII.50', 'pts', 'naggā nhāyantī dve', '30 nhānavaggo tatiyo.'),
    ('Vin VIII.55', 'pts', 'ūnavīsativassaṃ kumāribhūtaṃ vuṭṭhāpentī', '83 kumāribhūtavaggo aṭṭhamo.'),
    ('Vin VIII.56', 'pts', 'chattupāhanaṃ dhārentī dve', '| parivāro niṭṭhito.'),
    ('Vin III.48', 'bjt', 'dutiyasikkhāpadaṃ 1. sāvatthinidānaṃ', '-…pe…- ādikammikāyāti. dutiyasikkhāpadaṃ.'),
    ('Vin V.4', 'bjt', 'tena kho pana', 'dhāreyya, āpatti dukkaṭassāti.'),
    ('Vin V.51', 'bjt', 'bhikkhu atthatakaṭhino disaṅgamiko', 'kaṭhinuddhāro. apavinayanavakaṃ niṭṭhitaṃ.'),
    ('Vin VI.9', 'bjt', 'adhammakammadvādasakaṃ 1. tīhi', 'adhammakamma dvādasakaṃ niṭṭhitaṃ.'),
    ('Vin VI.10', 'bjt', 'dhammakammadvādasakaṃ 1. tīhi', 'niyassakamme dhammakammadvādasakaṃ niṭṭhitaṃ.'),
    ('Vin VI.87', 'bjt', 'idha pana bhikkhave,', 'mūlāyapaṭikassana avisuddhinavakaṃ niṭṭhitaṃ.'),
    ('Vin VI.88', 'bjt', 'idha pana bhikkhave,', 'āpattīhīti. mūlāyapaṭikassanavisuddhinavakaṃ niṭṭhitaṃ.'),
    ('Vin VII.26', 'bjt', '69. tena kho', 'tuṇhī. evametaṃ dhārayāmīti.'),
    ('Vin VIII.14', 'bjt', 'anādariyaṃ paṭicca ujjagghikāya', '-…pe…- ujjagghikavaggo dutiyo.'),
    ('Vin VIII.15', 'bjt', 'anādariyaṃ paṭicca khambhakatena', '-…pe…- khambhakatavaggo tatiyo.'),
    ('Vin VIII.19', 'bjt', 'anādariyaṃ paṭicca pādukārūḷhassa', 'terasa saṅghādisesā niṭṭhitā.'),
    ('Vin II.127', 'se', 'parimaṇḍalavaggo chabbīsati sāruppā', 'ādikammikassāti. parimaṇḍalavaggo paṭhamo.'),
    ('Vin II.128', 'se', 'ujjagghikavaggo sāvatthīnidānaṃ. tena', 'ādikammikassāti. ujjagghikavaggo dutiyo.'),
    ('Vin II.129', 'se', 'khambhakatavaggo sāvatthīnidānaṃ. tena', 'ādikammikassāti. khambhakatavaggo tatiyo.'),
    ('Vin II.130', 'se', 'sakkaccavaggo sāvatthīnidānaṃ. tena', 'ādikammikassāti. sakkaccavaggo catuttho.'),
    ('Vin II.131', 'se', 'kabaḷavaggo sāvatthīnidānaṃ. tena', 'kabaḷavaggo pañcamo. surusuruvaggo'),
    ('Vin IV.126', 'se', 'tena kho pana', 'anāpatti. anāpattipaṇṇarasakaṃ niṭṭhitaṃ.'),
    ('Vin IV.127', 'se', 'idha pana bhikkhave', 'dukkaṭassa. vaggāsamaggasaññipaṇṇarasakaṃ niṭṭhitaṃ.'),
    ('Vin IV.128', 'se', 'idha pana bhikkhave', 'dukkaṭassa. vematikapaṇṇarasakaṃ niṭṭhitaṃ.'),
    ('Vin IV.129', 'se', 'idha pana bhikkhave', 'dukkaṭassa. kukkuccapakatapaṇṇarasakaṃ niṭṭhitaṃ.'),
    ('Vin V.48', 'se', 'bhikkhu atthatakaṭhino cīvarāsāya', 'kaṭhinuddhāro. anāsādoḷasakaṃ niṭṭhitaṃ.'),
    ('Vin V.51', 'se', 'bhikkhu atthatakaṭhino disaṅgamiko', 'kaṭhinuddhāro. apavilāyananavakaṃ niṭṭhitaṃ.'),
    ('Vin VI.16', 'se', 'tīhi bhikkhave aṅgehi', 'adhammakamme dvādasakaṃ niṭṭhitaṃ.'),
    ('Vin VI.38', 'se', 'tīhi bhikkhave aṅgehi', 'ukkhepanīyakamme dhammakammadvādasakaṃ niṭṭhitaṃ.'),
    ('Vin VI.64', 'se', 'so parivutthaparivāso bhikkhūnaṃ', 'tuṇhī. evametaṃ dhārayāmīti.'),
    ('Vin VI.65', 'se', 'so mānattaṃ caranto', 'tuṇhī. evametaṃ dhārayāmīti.'),
    ('Vin VI.76', 'se', 'tena kho pana', 'tuṇhī. evametaṃ dhārayāmīti.'),
    ('Vin VI.77', 'se', 'tena kho pana', 'tuṇhī. evametaṃ dhārayāmīti.'),
    ('Vin VI.82', 'se', 'idha pana bhikkhave', 'dātabbo. chattiṃsakaṃ samattaṃ.'),
    ('Vin VI.87', 'se', 'idha pana bhikkhave', 'mūlāya avisuddhinavakaṃ niṭṭhitaṃ.'),
    ('Vin VI.88', 'se', 'idha pana bhikkhave', 'mūlāya visuddhinavakaṃ niṭṭhitaṃ.'),
    ('Vin VIII.14', 'se', 'anādariyaṃ paṭicca ujjagghikāya', '(paṭhamapārājike). ujjagghikavaggo dutiyo.'),
    ('Vin VIII.15', 'se', 'anādariyaṃ paṭicca khambhakatena', '(paṭhamapārājike). khambhakatavaggo tatiyo.'),
    ('Vin VIII.16', 'se', 'anādariyaṃ paṭicca asakkaccaṃ', '(paṭhamapārājike). piṇḍapātavaggo catuttho.'),
    ('Vin I.21', 'ke', 'tena kho pana', 'dutiyasaṅghādisesaṃ niṭṭhitaṃ .'),
    ('Vin I.34', 'ke', 'tena samayena buddho', 'vācāya saṅghādisesassa .'),
    ('Vin II.119', 'ke', 'tena samayena buddho', 'sattamasikkhāpadaṃ niṭṭhitaṃ .'),
    ('Vin IV.103', 'ke', 'na bhikkhave tadahuposathe', 'saṅghena aññatra antarāyā'),
    ('Vin IV.105', 'ke', 'na bhikkhave bhikkhuniyā', 'uddānā vatthuvibhūtakāraṇāti .'),
    ('Vin IV.127', 'ke', 'idha pana bhikkhave', 'vaggasamaggasaññipaṇṇarasakaṃ niṭṭhitaṃ .'),
    ('Vin IV.129', 'ke', 'idha pana bhikkhave', 'kukkuccappakatapaṇṇarasakaṃ niṭṭhitaṃ .'),
    ('Vin IV.135', 'ke', 'na bhikkhave tadahuppavāraṇāya', 'saṅghena aññatra antarāyā'),
    ('Vin V.16', 'ke', 'tena kho pana', 'bhesajjaanuññātabhāṇavāraṃ paṭhamaṃ .'),
    ('Vin V.48', 'ke', 'bhikkhu atthatakaṭhino cīvarāsāya', 'anāsādoḷasakaṃ niṭṭhitaṃ .'),
    ('Vin V.88', 'ke', 'pañca saṅghā catuvaggo', '. vīsativaggakaraṇaṃ .'),
    ('Vin V.91', 'ke', 'idha pana bhikkhave', 'ukkhipati dhammakammanti .'),
    ('Vin V.106', 'ke', 'idha pana bhikkhave', 'cakkaṃ kātabbaṃ .'),
    ('Vin V.125', 'ke', 'athakho bhagavato rahogatassa', 'sāvatthī tenupasaṅkamiṃsu .'),
    ('Vin VI.38', 'ke', 'tīhi bhikkhave aṅgehi', 'ukkhepanīyakamme dhammakammadvādasakaṃ niṭṭhitaṃ'),
    ('Vin VI.51', 'ke', 'tena kho pana', 'mānattārahavattaṃ niṭṭhitaṃ .'),
    ('Vin VI.63', 'ke', 'so parivutthaparivāso mānattāraho', 'evametaṃ dhārayāmīti .'),
    ('Vin VI.64', 'ke', 'so parivutthaparivāso bhikkhūnaṃ', 'evametaṃ dhārayāmīti .'),
    ('Vin VI.76', 'ke', 'tena kho pana', 'evametaṃ dhārayāmīti .'),
    ('Vin VI.87', 'ke', 'idha pana bhikkhave', 'avisuddhinavakaṃ niṭṭhitaṃ .'),
    ('Vin VIII.14', 'ke', 'mahāvibhaṅge soḷasa mahāvārā', 'ujjagghikavaggo dutiyo .'),
    ('Vin VIII.15', 'ke', 'anādariyaṃ paṭicca khambhakatena', 'khambhakatavaggo tatiyo .'),
    ('Vin VIII.16', 'ke', 'anādariyaṃ paṭicca asakkaccaṃ', 'piṇḍapātavaggo catuttho .'),
    ('Vin VIII.44', 'ke', 'bhikkhunīvibhaṅge soḷasa mahāvārā', 'ārāmavaggo chaṭṭho .'),
]


@pytest.fixture(scope='module')
def units():
    from foureditions.alignment import collate as co
    return co._units()


@pytest.mark.parametrize('uid, e, first, last', VINAYA_EDGES)
def test_the_vinaya_unit_is_collated_with_its_own_text(units, uid, e, first, last):
    from foureditions.alignment import collate as co
    sheets, report = {}, {}
    text = co.texts(units, co.locate(units, uid), report, sheets)[e]
    if (uid, e) in co.WINDOW_EXCEPTIONS:
        text = co._window_exception(co._with_origins(text, co._address_sheets(sheets, e)), sheets, e, report)
        assert text, report
    words = str(text).split()
    assert (' '.join(words[:3]), ' '.join(words[-3:])) == (first, last)


#: unit → siglum → place → what the note says there, None where there is no note of that edition
@pytest.mark.parametrize('uid, at', [
    ('Vin I.13', {'Ee': {2001: '', 2027: '', 2793: None, 2841: None, 2847: None, 2876: None, 2884: '', 2886: '',
        2902: None, 2907: '', 2910: '', 2920: '', 2928: '', 2994: ''}, 'Se': {3098: '', 3112: '', 3144: '', 3149: '',
        3153: '', 3165: ''}, 'Ke': {3098: '', 3112: '', 3144: '', 3149: '', 3153: '', 3165: ''}}),
    ('Vin I.16', {'Ee': {741: '', 1703: None, 1718: None, 1745: None}}),
    ('Vin II.127', {'Ee': {336: None, 434: None, 534: None}}),
    ('Vin III.11', {'Ee': {361: None}}),
    ('Vin IV.86', {'Se': {9: None}}),
    ('Vin IV.95', {'Ee': {739: None}}),
    ('Vin IV.117', {'Se': {669: None, 674: None, 703: None, 710: None, 720: None, 734: None, 741: None},
        'Ke': {669: None, 674: None, 703: None, 710: None, 720: None, 734: None, 741: None}}),
    ('Vin V.54', {'Ee': {133: '', 138: ''}, 'Se': {206: None}, 'Ke': {206: None}, 'Ce': {206: None}}),
    ('Vin VI.34', {'Ee': {126: ''}}),
    ('Vin VII.28', {'Ee': {56: '', 81: '', 89: ''}}),
    ('Vin VII.34', {'Ee': {450: None, 453: None, 458: None, 464: None, 511: '', 523: ''}}),
    ('Vin VII.35', {'Ce': {317: None, 319: None}}),
    ('Vin VII.46', {'Ce': {187: None}}),
    ('Vin VIII.14', {'Ee': {258: ''}}),
    ('Vin VIII.15', {'Ce': {58: '', 79: None, 97: '', 113: '', 187: '', 193: None, 205: '', 213: None}}),
    ('Vin VIII.16', {'Ce': {24: None, 27: None, 44: None, 218: None}}),
    ('Vin VIII.17', {'Ce': {28: None}}),
])
def test_the_vinaya_notes_set_by_hand(units, uid, at):
    from foureditions.alignment import collate as co
    got = co.aparato(units, co.locate(units, uid))
    assert 'excepción de nota sin su sitio' not in got[3]
    for sig, places in at.items():
        seen = {v.position: v.readings[sig] for v in got[1] if sig in v.readings}
        # a silence may be told in one note with the words around it (`SILENCE_AT_OWN_MARK`,
        # 2026-12-26: Vin I.16 and V.54, Eᵉ); a note stands at the last word of its lemma
        silent = {p for v in got[1] if v.readings.get(sig) == ''
                  for p in range(v.position - len(v.base.split()) + 1, v.position + 1)}
        assert {p: '' if x == '' and p in silent else seen.get(p) for p, x in places.items()} == places, sig


def test_only_the_readings_of_the_short_list_enter_by_the_page(monkeypatch):
    """Checked one by one on the page: that reading of that edition, and no other (2026-12-23)."""
    from foureditions.apparatus import collated as cl
    from foureditions.verification import verify as ve
    said = {'posicion': 163, 'testigos': {'Ee': {'silencio': 'om.'}, 'Ce': {'silencio': 'om.'}}}
    assert cl._one_by_one('SN 2.29', said, 'Ee')
    assert not cl._one_by_one('SN 2.29', said, 'Ce') and not cl._one_by_one('SN 2.28', said, 'Ee')
    assert not cl._one_by_one('SN 2.29', {**said, 'posicion': 162}, 'Ee')
    assert not cl._one_by_one('SN 2.29', {**said, 'testigos': {'Ee': {'lectura': 'x'}}}, 'Ee')
    monkeypatch.setattr(ve, '_place', lambda p: 43)
    p = {'unidad': 'Vibh I.17', 'edicion': 'Ee', 'clase': 'lectura', 'lectura': 'vijambhikā', 'aparato': False}
    assert ve._of_the_routes(p, None) == (True, '', 2)
    for other in ({'edicion': 'Ce'}, {'lectura': 'vijambhitā'}, {'clase': 'omisión'}, {'aparato': True}):
        assert not ve._of_the_routes({**p, **other}, None)[0]
    assert not (cl.PRINTED_PAGE or ve.PRINTED_PAGE) and len(cl.confirmed_one_by_one()) == 3
