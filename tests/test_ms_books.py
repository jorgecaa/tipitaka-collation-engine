"""The 1:1 mapping of the VRI and the Mahāsaṅgīti (`ms_books.py`; `docs/PLAN-ms-mapeo-1a1.md`).

Each case is one the mapping was built to fix; its run is measured on the corpus tables."""
import pytest

ms = pytest.importorskip('ms')
pytestmark = pytest.mark.skipif(not ms.archivos(), reason='sin la copia ms-pli/')

from foureditions.alignment import collate as co        # noqa: E402
from foureditions.sources import ms_books as mb          # noqa: E402


def _run(uid):
    U = co._units()
    i = co.locate(U, uid)
    f = next(x.file for x in co._vri_span(U, i))
    runs, _, vri_of, pairs = mb.unit_runs(f, U)
    al = mb.book_alignment(f)
    a, b = runs[i]
    ids = list(dict.fromkeys(w[0] for w in al['ms'][a:b]))
    text = ' '.join(t for _, t in mb.unit_text(f, i, runs))
    va, vb = vri_of[i]
    same = sum(1 for t in range(va, vb) if t in pairs and a <= pairs[t] < b) / (vb - va)
    return ids, text, b - a, vb - va, same


def test_el_orden_del_vinaya_es_el_del_texto_no_el_alfabetico():
    t = mb.table()['vin01m']
    assert t[0] == 'pli-tv-bu-vb-pj1' and t[-1] == 'pli-tv-bu-vb-np30'
    assert t.index('pli-tv-bu-vb-ss1') < t.index('pli-tv-bu-vb-ay1')


def test_sn_35_24_no_recibe_el_sutta_siguiente():
    ids, text, n_ms, _, _ = _run('SN 35.24')
    assert ids == ['sn35.24'] and text.endswith('Dutiyaṃ.')


def test_mn_10_no_se_completa_con_mn_11():
    ids, *_ = _run('MN 10')
    assert ids == ['mn10']


def test_vin_vi_57_recibe_su_parrafo_y_no_el_capitulo():
    ids, _, n_ms, n_vri, same = _run('Vin VI.57')
    assert ids == ['pli-tv-kd13'] and n_ms < 1.1 * n_vri and same > 0.95


def test_dhs_i_11_recibe_todo_su_texto():
    ids, _, n_ms, n_vri, same = _run('Dhs I.11')
    assert ids == ['ds2.4.1', 'ds2.4.2'] and n_ms > 0.95 * n_vri and same > 0.9


def test_dos_textos_casi_iguales_no_se_cruzan():
    assert _run('Vv 75')[0] == ['vv75'] and _run('Vv 76')[0] == ['vv76']


def test_the_line_that_opens_a_part_of_the_vibhanga_goes_where_the_vri_has_it():
    _, text, *_ = _run('Vin I.38')                      # the VRI has it at the end of the rule before
    assert text.endswith('1. Paṭhamaaniyatasikkhāpada Ime kho panāyasmanto dve aniyatā dhammā uddesaṃ āgacchanti.')
