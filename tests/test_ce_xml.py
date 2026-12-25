"""Cᵉ in XML, made on the fly with its extended peyyālas marked, and read back (`sources.ce_xml`)."""
import hashlib
import importlib.util
import os
import xml.etree.ElementTree as ET

import pytest

from foureditions.sources import bjt, ce_peyyala as cp, ce_xml, layout_kinds as lk

FILES = ('vp-cv', 'an-10', 'mn-1-2', 'ap-pat-3', 'kn-jat', 'anya-vm-12')


def _passages(file):
    return {x['from']: x for x in cp.passages(file)[0]}


# --- the words ---------------------------------------------------------------------------------

@pytest.mark.parametrize('file', FILES)
def test_las_palabras_son_las_de_siempre_y_en_el_mismo_orden(file):
    for n in bjt._pages(file):
        assert ce_xml.page(file, n).words == lk.bjt_sheet(file, n, True)[0], (file, n)


def test_el_texto_del_cotejo_sale_del_xml_y_se_puede_saltar(monkeypatch):
    with_xml = lk.bjt_text('vp-cv', 4, True)
    monkeypatch.setattr(ce_xml, 'page', lambda f, n: None)
    assert lk.bjt_text('vp-cv', 4, True) == ''                      # it is read from there
    monkeypatch.setattr(ce_xml, 'FROM_XML', False)
    assert lk.bjt_text('vp-cv', 4, True) == with_xml and '<' not in with_xml
    assert ce_xml.xml('vp-cv', 99999) is None


@pytest.mark.parametrize('words', [[], ['a'], ['a<b', '&', '"c"', "d'"], ['-…pe…-', 'hoti…pe…', '…']])
def test_cada_palabra_vuelve_letra_por_letra(words):
    got = ce_xml.read(ce_xml.page_xml('vp-cv', 4, [('paragraph', words), ('gatha', [])]))
    assert got.words == tuple(words) and (got.number, got.volume, got.edition) == (4, 'vp-cv', 'C')


def test_el_aparato_y_sus_llamadas_no_estan():
    seen = 0
    for file in FILES:
        for n, p in bjt._pages(file).items():
            xml = ce_xml.xml(file, n)
            assert '{' not in xml
            for note in p.footnotes:
                seen += 1
                assert note.strip() not in xml
    assert seen > 50


def test_los_archivos_fuente_no_cambian():
    path = os.path.join(bjt.CORPUS, 'mn-1-2.json')

    def sha():
        with open(path, 'rb') as fh:
            return hashlib.sha256(fh.read()).hexdigest()
    before = sha()
    ce_xml.xml.cache_clear()
    assert ce_xml.xml('mn-1-2', 214) and sha() == before


# --- the passages ------------------------------------------------------------------------------

def test_el_pasaje_va_entre_sus_etiquetas():
    root = ET.fromstring(ce_xml.xml('vp-cv', 4))
    x = next(e for e in root.iter(ce_xml.TAG) if e.get('ref') == 'vp-cv:4#79')
    assert ''.join(x.itertext()).split() == _passages('vp-cv')['vp-cv:4#79']['text'].split()
    assert ce_xml.Passage('vp-cv:4#79', 79, 87) in ce_xml.page('vp-cv', 4).passages


def test_una_abreviacion_es_pe_y_no_un_pasaje():
    root = ET.fromstring(ce_xml.xml('vp-cv-5', 174))
    assert '…pe…' in [e.text for e in root.iter('pe')]
    assert not any(list(e.iter('pe')) for e in root.iter(ce_xml.TAG))


@pytest.mark.parametrize('file', FILES[:3])
def test_cada_referencia_esta_en_sus_paginas_entera_y_una_vez(file):
    parts = {}
    for n in sorted(bjt._pages(file)):
        got = ce_xml.page(file, n)
        for p in got.passages:
            parts.setdefault(p.ref, []).append((p.part, ' '.join(got.words[p.first - 1:p.last])))
    assert parts.keys() == _passages(file).keys()
    for ref, x in _passages(file).items():
        assert ' '.join(t for _, t in parts[ref]) == x['text']
        assert [k for k, _ in parts[ref]] in ([''], ['I', 'F'])


def test_un_pasaje_que_pasa_de_pagina_se_cierra_y_se_abre():
    a, b = ce_xml.page('an-10', 10).passages[-1], ce_xml.page('an-10', 12).passages[0]
    assert (a.ref, a.part, b.ref, b.part, b.first) == ('an-10:10#125', 'I', 'an-10:10#125', 'F', 1)
    assert a.last == len(lk.bjt_sheet('an-10', 10, True)[0])


def test_los_dudosos_no_se_marcan():
    assert ce_xml.page('ap-pug', 352).passages == () and ce_xml.page('ap-dhk', 88).passages == ()


def test_una_referencia_que_ya_no_casa_no_se_marca(monkeypatch):
    good = cp._table(cp.MARKED)['vp-cv']
    monkeypatch.setattr(cp, '_table', lambda path: {'vp-cv': [{**good[0], 'check': 'x'}, good[1]]})
    for f in (cp.passages, ce_xml._by_page):
        f.cache_clear()
    try:
        assert [p.ref for ps in ce_xml._by_page('vp-cv').values() for p in ps] == [good[1]['from']]
        assert cp.passages('vp-cv')[1] == 1
    finally:
        for f in (cp.passages, ce_xml._by_page):
            f.cache_clear()


def test_compilado_y_python_dan_lo_mismo():
    spec = importlib.util.spec_from_file_location('ce_xml_py', ce_xml.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module._COMPILED_MODULE is None
    for n in (2, 4, 6):
        xml = module.xml('vp-cv', n)
        assert xml == ce_xml.xml('vp-cv', n) and tuple(module.read(xml)) == tuple(ce_xml.read(xml))
