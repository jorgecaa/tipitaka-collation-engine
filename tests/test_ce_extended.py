"""The extended peyyālas of Cᵉ in the collation (docs/PLAN-peyyalas-extendidos-ce.md, phase 3)."""
import functools

import pytest

from foureditions.alignment import collate as co
from foureditions.sources import ce_peyyala as cp


@functools.lru_cache(maxsize=None)
def _collated(uid: str, on: bool = True) -> tuple:
    before, co.CE_PEYYALA = co.CE_PEYYALA, on
    try:
        units, report, sheets = co._units(), {}, {}
        txt = co.texts(units, co.locate(units, uid), report, sheets=sheets)
        return co.variantes(txt, report, sheets), report
    finally:
        co.CE_PEYYALA = before


def _ce(uid: str, on: bool = True) -> list:
    """[(lemma, reading, written whole?)] of Cᵉ."""
    vs = _collated(uid, on)[0]
    return [(v.base, v.readings['Ce'], 'Ce' in (v.complete or ())) for v in vs if 'Ce' in v.readings]


def _words(file: str, page: int, first: int, last: int) -> list:
    return [co.Word(f'w{n}', ((f'{file}:{page}', n),)) for n in range(first, last + 1)]


@pytest.mark.parametrize('uid,begins,ends', [
    ('MN 63', 'antavā lokoti', 'maraṇāti vā'),
    ('MN 96', 'adinnādānā paṭivirato', 'abyāpannacitto hoti'),
    ('MN 25', 'bhikkhu andhamakāsi', 'adassanaṃ gato'),
    ('AN 4.181', 'ayaṃ dukkhasamudayoti', 'yathābhūtaṃ pajānāti'),
])
def test_el_pasaje_extendido_frente_a_la_marca_se_dice_entero(uid, begins, ends):
    """The words before the mark are repeated: only the formula says where the passage begins."""
    def whole(on):
        return [r for lemma, r, full in _ce(uid, on)
                if full and ' '.join(r.split()[len(lemma.split()):]).startswith(begins) and r.endswith(ends)]
    assert len(whole(True)) == len(whole(False)) + 1            # MN 25 has others, already told
    assert not [r for _, r, full in _ce(uid) if not full and begins in r and ends in r]
    assert _collated(uid)[1]['in full situado por su peyyāla extendido']


def test_una_omision_y_un_pasaje_entero_no_son_una_sola_lectura():
    """Tha-ap 111: Cᵉ has not «catupaññāsito kappe …», and writes whole what «paṭisambhidā catasso
    …pe…» leaves out."""
    assert any('sacchikatā' in r and not full for _, r, full in _ce('Tha-ap 111', False))
    now = _ce('Tha-ap 111')
    assert ('catasso', 'catasso ca vimokkhāpi ca aṭṭhime chaḷabhiññā sacchikatā', True) in now
    assert ('kappe', '', False) in now
    assert not any('sacchikatā' in r and not full for _, r, full in now)


def test_no_se_dicen_omitidas_palabras_que_vienen_despues_en_el_mismo_texto():
    """Dhātuk I.6: eleven silences of Cᵉ that were not, in the first version of the rule."""
    assert _ce('Dhātuk I.6') == _ce('Dhātuk I.6', False)


def test_una_palabra_de_mas_dentro_de_un_pasaje_que_la_base_tambien_escribe_sigue_saliendo():
    """MN 138, «taṃ tatiyaṃ jhānaṃ»: inside a marked passage, and a reading all the same."""
    assert any(r.split()[-1:] == ['taṃ'] or ' taṃ' in r for _, r, full in _ce('MN 138') if not full)
    assert _ce('MN 138') == _ce('MN 138', False)


def test_los_pasajes_se_reconocen_por_la_procedencia_de_sus_palabras():
    ref = 'vp-cv:4#79'
    assert co._extended_in(_words('vp-cv', 4, 79, 87)) == [(0, 8, ref)]
    assert co._extended_in(_words('vp-cv', 4, 77, 90)) == [(2, 10, ref)]
    assert co._extended_in(_words('vp-cv', 4, 79, 86)) == []            # not whole
    assert co._extended_in([co.Word('ananucchavikaṃ')]) == []           # no origin, nothing said
    page = [w for p, a, b in ((10, 125, 149), (12, 1, 18)) for w in _words('an-10', p, a, b)]
    assert (0, 42, 'an-10:10#125') in co._extended_in(page)             # across two pages


def test_el_pasaje_ha_de_empezar_en_la_marca_y_el_texto_seguir_igual():
    passage = _words('vp-cv', 4, 79, 87)

    def rows(words, base='kathaṃ', own='kathaṃ'):
        return [['bhagavā', 'bhagavā'], ['', co.Text(words)], [base, own]]

    def said(words, **k):
        return co._extended_at_mark(rows(words, **k), 0, 1, 2, words)
    assert said(passage)
    assert said(_words('vp-cv', 4, 77, 87))
    assert not said(_words('vp-cv', 4, 76, 87))                         # three words before it
    assert not said(passage, own='') and not said(passage, own='saccaṃ')


def test_una_palabra_distinta_dentro_del_pasaje_queda_en_el_informe():
    assert co._extended_other_words(_words('vp-mv', 94, 7, 15)) == \
        [['vp-mv:94#7', 'ananucchaviyaṃ', 'ananucchavikaṃ']]
    entries, texts = cp._by_formula()
    times = texts['vigarahi buddho bhagavā …pe… kathaṃ hi nāma']
    most = max(times, key=times.get)
    ref = next(k for k, x in entries.items() if cp._plain(x['text']) == most and x['short'].startswith('vigarahi'))
    assert cp.usual(ref) == (most, '')                                  # nothing to compare it with
    assert cp.usual('vp-cv:4#1') == ('', '')


def test_las_referencias_entran_en_las_huellas(monkeypatch):
    from foureditions.apparatus import collated
    seen = []
    monkeypatch.setattr(collated, '_fingerprint_of', lambda routes, content=True: seen.extend(routes) or 'x')
    assert 'peyyāla extendidos de Cᵉ' in collated.entries_fingerprint([])
    before = sum(str(r).endswith('ce-peyyala.json') for r in seen)
    collated.collation_fingerprint([])
    assert before == 1 and sum(str(r).endswith('ce-peyyala.json') for r in seen) == 3
