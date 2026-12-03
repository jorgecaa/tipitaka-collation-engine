"""Phase B of PLAN-direccion-por-palabra.md: every witness word carries its
sheet address through the collation, and a reading's address is checked
against the sheet. Model 1 (Jorge, 2026-11-12): identity is kept, never
rebuilt by re-alignment."""
import pickle

import pytest

from foureditions.alignment import collate
from foureditions.apparatus import collated

BASE = collate.SIGLUM[collate.BASE]


def test_una_palabra_lleva_su_origen_y_sigue_siendo_texto():
    w = collate.Word('kho', (('x:1', 3),))
    assert w == 'kho' and hash(w) == hash('kho') and w.origin == (('x:1', 3),)
    t = collate.Text([w, collate.Word('ahaṃ', (('x:1', 4),))])
    assert t == 'kho ahaṃ' and [x.origin for x in t.split()] == [(('x:1', 3),), (('x:1', 4),)]
    assert t.split(' ') == ['kho', 'ahaṃ']               # with arguments, plain split
    assert pickle.loads(pickle.dumps(t)).split()[1].origin == (('x:1', 4),)
    assert collate._wjoin(t.split()).origin == (('x:1', 3), ('x:1', 4))
    assert [x.origin for x in collate._wsplit('a b', w)] == [(('x:1', 3),), (('x:1', 3),)]


def test_la_preparacion_por_palabra_da_el_mismo_texto_que_entera():
    page = 'Evaṃ me sutaṃ. 2. Ekaṃ samayaṃ …pe… bhagavā, rājagahe; vi viharati 12'
    t = collate._for_collation_words(collate._with_origins(page, [('p:1', page)]))
    assert str(t) == collate._for_collation(page)
    assert all(w.origin for w in t.split())
    assert t.split()[0].origin == (('p:1', 1),)
    assert t.split()[-1].origin == (('p:1', 11),)          # `12` dropped, `viharati` is word 11


def _fake(base_words: list, per_sheet: int):
    """A witness that is the base, cut into sheets of `per_sheet` words."""
    return [(f's:{k // per_sheet + 1}', ' '.join(base_words[k:k + per_sheet]))
            for k in range(0, len(base_words), per_sheet)]


@pytest.fixture(scope='module')
def base():
    units = collate._units()
    i = collate.locate(units, 'SN 56.11')
    return collate._for_collation(collate.texts(units, i, {})[collate.BASE]).split()[:120]


def _variants(base, sheets, witness: str = None):
    txt = {collate.BASE: ' '.join(base), 'bjt': witness or ' '.join(t for _, t in sheets)}
    report = {}
    vs = collate.variantes(txt, report, {'bjt': sheets})
    return vs, report


def test_una_lectura_plantada_recibe_la_direccion_de_su_palabra(base):
    words = list(base)
    k = 47                                           # inside sheet 2 (sheets of 30)
    words[k] = words[k][:-1] + ('x' if words[k][-1] != 'x' else 'y')
    vs, report = _variants(base, _fake(words, 30))
    hit = [v for v in vs if v.readings.get('Ce') == words[k]]
    assert len(hit) == 1
    d = hit[0].address['Ce']
    assert d == {'start': ('s:2', 18), 'end': ('s:2', 18), 'check': 'literal'}
    assert report['direcciones']['Ce'] == {'literal': 1}


def test_la_direccion_cruza_la_hoja_cuando_la_lectura_lo_hace(base):
    words = list(base)
    words[29] = words[29] + 'x'                      # last word of sheet 1
    words[30] = words[30] + 'x'                      # first word of sheet 2
    vs, _ = _variants(base, _fake(words, 30))
    starts = {v.address['Ce']['start'] for v in vs if v.address}
    ends = {v.address['Ce']['end'] for v in vs if v.address}
    assert ('s:1', 30) in starts and ('s:2', 1) in ends
    assert all(v.address['Ce']['check'] == 'literal' for v in vs if v.address)


def test_una_omision_no_lleva_direccion(base):
    words = list(base)
    del words[40]
    vs, _ = _variants(base, _fake(words, 30))
    om = [v for v in vs if v.readings.get('Ce') == '']
    assert om and all(not (v.address or {}).get('Ce') for v in om)


def test_lo_que_se_cuenta_sin_origen_no_recibe_direccion(base):
    words = list(base)
    words[47] = words[47] + 'x'
    sheets = _fake(words, 30)
    sheets[1] = (sheets[1][0], sheets[1][1].replace(words[47], 'zzz'))   # sheet lacks the word
    vs, report = _variants(base, sheets, witness=' '.join(words))
    hit = [v for v in vs if v.readings.get('Ce') == words[47]]
    assert hit and not (hit[0].address or {}).get('Ce')
    assert report['direcciones']['Ce'].get('sin origen') == 1


def test_el_xml_escribe_at_solo_para_literal_y_division(monkeypatch):
    monkeypatch.setattr(collated, 'WORD_ADDRESS', True)
    from foureditions.sources import raw_map
    monkeypatch.setattr(raw_map, 'raw_span', lambda s, a, b: 'Kho,')
    nota = {'direcciones': {'Ce': {'start': ('mn-1:136', 4), 'end': ('mn-1:136', 5), 'check': 'division'},
                            'Ee': {'start': ('MN I 1', 2), 'end': ('MN I 1', 2), 'check': 'transformed'}}}
    assert collated.word_address_attrs(nota, 'Ce') == {'at': 'mn-1:136#4-5', 'at-check': 'division', 'raw': 'Kho,'}
    assert collated.word_address_attrs(nota, 'Ee') == {}
    assert collated.address_text(('a:1', 30), ('a:2', 2)) == 'a:1#30..a:2#2'


def test_los_lectores_del_xml_llevan_at_y_raw_con_comillas_simples():
    """Phase D: `xml_notes` carries `at`/`at-check`/`raw`, also when `raw` is
    written with single quotes because the edition's token has a `"`."""
    from foureditions.apparatus import xml_notes
    a = xml_notes._attributes('''wit="Ee" reading="vassānīti iti" at="AN V 172#3-4" '''
                              '''at-check="division" raw='vassānī" ti iti'/''')
    assert a['raw'] == 'vassānī" ti iti' and a['at'] == 'AN V 172#3-4'
    assert xml_notes._attributes('''reading="kho 'haṃ" q=""''') == {'reading': "kho 'haṃ", 'q': ''}


def test_raw_map_numera_la_hoja_como_el_cotejo():
    """`raw_map.sheet` normalises a PTS page with the volume as the collation passes it (the `pts`
    book number), so the per-volume marks (`--pa--.` of Oldenberg → `…pe…` `.`) count the same;
    with the volume's name every later address was read shifted (Vin III 27: +3)."""
    from foureditions.alignment import pali_norm as pn
    from foureditions.sources import pts, raw_map
    page = pts.page('Vin III', 27)
    if page is None:
        pytest.skip('sin la PTS de GRETIL')
    words = raw_map.sheet('Ee', 'Vin III 27')[0]
    assert words == pn.normalize(page.text, 'pts', libro=pts.book('Vin III').book_no).split()
    assert '--pa--.' not in words
    assert words[269] == 'ariyakassa'          # the XML's `at="Vin III 27#270"` (vin01m, n. 122)


def test_variante_partida_aparta_la_omision_de_al_lado():
    """Jorge, 2026-11-22 («apartar ambas»): a set-aside reading `word+something` takes the
    omission of the next word with it, unless the something is the next base word (division)."""
    from foureditions.apparatus import collated as K

    class V:
        def __init__(self, readings, silent=None):
            self.readings, self._s = readings, silent or {}

        def silent(self, t):
            return self._s.get(t)

    def run(base, notes, variants, set_aside):
        excluded = {k: ('x', '', None, '') for k in set_aside}
        K._split_variant({'lema_base': base, 'notas': notes}, variants, excluded, {}, {})
        return excluded

    assert K.split_suffix('pānenapi', 'pānena') == 'pi'
    assert K.split_suffix('pānenaṃ', 'pānena') is None
    base = ['annena', 'pānena', 'ca', 'cīvarena']
    notes = [{'_k': 1, 'lema': 'pānena', 'posicion': 2}, {'_k': 2, 'lema': 'ca', 'posicion': 3}]
    variants = {1: (V({'Se': 'pānenapi'}),), 2: (V({'Se': ''}, {'Se': 'om.'}),)}
    assert (2, 'Se') in run(base, notes, variants, [(1, 'Se')])
    assert (2, 'Se') not in run(base, notes, variants, [])
    base = ['ye', 'hi', 'keci', 'samaṇā']
    notes = [{'_k': 1, 'lema': 'ye', 'posicion': 1}, {'_k': 2, 'lema': 'hi', 'posicion': 2}]
    variants = {1: (V({'Se': 'yekeci'}),), 2: (V({'Se': ''}, {'Se': 'om.'}),)}
    assert (2, 'Se') not in run(base, notes, variants, [(1, 'Se')])
