"""The extended peyyālas of Cᵉ (`sources.ce_peyyala`): what is marked, what is left as doubtful and what
is not touched. The passages are real (docs/PLAN-peyyalas-extendidos-ce.md)."""
import importlib.util
import json

import pytest

from foureditions.alignment import pali_norm as pn
from foureditions.sources import bjt, ce_peyyala as cp

FEW = ('vp-cv', 'vp-cv-5', 'vp-mv', 'an-3', 'an-3-2', 'ap-pug', 'an-4-2', 'kn-iti')


def _tables():
    return [json.load(open(p, encoding='utf-8')) for p in (cp.MARKED, cp.DOUBTFUL)]


@pytest.fixture(scope='module')
def tables():
    return _tables()


@pytest.fixture(scope='module')
def few():
    """The detector over a few files, with their own marks and those of one file of the VRI: fewer marks
    than the table's, so it is only compared with itself."""
    return _few(cp)


def _few(module):
    streams = {f: module.ce_stream(f) for f in FEW}
    formulas = {}
    for f, s in streams.items():
        module.add_formulas(formulas, 'Ce', f, s)
    module.add_formulas(formulas, 'Be', 's0303m', module.vri_stream('s0303m'))
    out = {}
    for f, s in streams.items():
        good, apart, _ = module.choose(formulas, s, module.candidates(formulas, f, s))
        out[f] = ([module.reference(formulas, s, c) for c in good],
                  [module.reference(formulas, s, c, why) for c, why in apart])
    return out


def _over(entries, file, page, a, b):
    """The entries of a page that share a word with `a`..`b`."""
    return [x for x in entries if cp.place(x['from'])[:2] == (file, page)
            and cp.place(x['from'])[2] <= b and cp.place(x['to'])[2] >= a]


# --- the examples of the plan ------------------------------------------------------------------

@pytest.mark.parametrize('file,page,first,last,start,end', [
    ('vp-cv', 4, 79, 87, 'Ananucchavikaṃ', 'akaraṇīyaṃ.'),
    ('vp-mv', 94, 7, 15, 'ananucchaviyaṃ', 'akaraṇīyaṃ.'),
    ('an-3', 244, 117, 121, 'Upasaṅkamitvā', 'nisīdi.')])
def test_un_pasaje_extendido_se_marca_con_sus_limites(tables, file, page, first, last, start, end):
    x, = _over(tables[0]['passages'], file, page, first, last)
    assert (x['from'], x['to']) == (f'{file}:{page}#{first}', f'{file}:{page}#{last}')
    words = x['text'].split()
    assert (words[0], words[-1], len(words)) == (start, end, x['words'])


@pytest.mark.parametrize('file,page', [('ap-dhk', 88), ('ap-pug', 352)])
def test_un_comienzo_repetido_dentro_es_dudoso_y_no_se_marca(tables, file, page):
    marked, doubtful = ([x for x in t['passages'] if cp.place(x['from'])[:2] == (file, page)] for t in tables)
    assert marked == [] and doubtful
    assert any(cp.REPEATED in x['doubt'] for x in doubtful)


def test_una_repeticion_que_no_es_peyyala_no_se_marca(tables):
    """«vuttaṃ hetaṃ bhagavatā vuttamarahatāti me sutaṃ» opens each sutta of the Itivuttaka."""
    tokens = cp.printed('kn-iti', (318, 1), (318, 40)).lower().split()
    at = next(i for i in range(len(tokens)) if tokens[i:i + 2] == ['vuttaṃ', 'hetaṃ'])
    assert not _over(tables[0]['passages'], 'kn-iti', 318, at + 1, at + 7)


# --- what never happens ------------------------------------------------------------------------

def test_lo_marcado_no_tiene_marcas_ni_declaraciones_ni_llamadas_ni_se_solapa(tables):
    for t in tables:
        last = {}
        for x in t['passages']:
            assert '…' not in x['text'] and '{' not in x['text'] and 'vitthāretabb' not in x['text'].lower()
            (f, *a), (g, *b) = cp.place(x['from']), cp.place(x['to'])
            assert f == g and last.get(f, [0, 0]) < a <= b
            last[f] = b
            assert not f.startswith(cp.OUT_OF_SCOPE)


def test_cada_dudoso_lleva_su_motivo_y_lo_marcado_no(tables):
    assert all('doubt' not in x for x in tables[0]['passages'])
    assert all(x['doubt'] and set(x['doubt']) <= set(cp.DOUBTS) for x in tables[1]['passages'])
    assert all(x['words'] <= cp.LONGEST or cp.LONG in x['doubt'] for x in tables[1]['passages'])


def test_lo_marcado_comparte_el_contexto_que_pide_su_largo(tables):
    for x in tables[0]['passages']:
        assert x['words'] <= cp.LONGEST
        assert max(e['context'] for e in x['evidence']) >= cp.needed(x['words'])


def test_el_aparato_no_esta_en_el_texto(tables):
    """The passage is a stretch of the body: none of its words comes from the notes."""
    seen = 0
    for x in tables[0]['passages'][::400]:
        f, page, _ = cp.place(x['from'])
        if page != cp.place(x['to'])[1]:
            continue
        body = ' '.join(bjt.clean(pn.normalize(e.text, 'bjt', fold_case=False, libro=f)).strip()
                        for e in bjt.page(f, page).entries)         # `footnotes` is not in `entries`
        assert x['text'] in ' '.join(body.split())
        seen += 1
    assert seen > 10


# --- the references ----------------------------------------------------------------------------

def test_un_pasaje_que_pasa_de_pagina_se_lee_entero(tables):
    x = next(x for x in tables[0]['passages'] if cp.place(x['from'])[1] != cp.place(x['to'])[1])
    f, *a = cp.place(x['from'])
    assert cp.printed(f, tuple(a), cp.place(x['to'])[1:]) == x['text']


def test_una_referencia_cuya_huella_no_coincide_no_se_aplica(tables):
    x = next(x for x in tables[0]['passages'] if x['from'].startswith('vp-cv:4#'))
    f, page, n = cp.place(x['from'])
    moved = {**x, 'from': f'{f}:{page}#{n + 1}', 'to': f'{f}:{page}#{cp.place(x["to"])[2] + 1}'}
    gone = {**x, 'to': f'{f}:{page}#99999'}
    assert cp.current(f, [x, moved, gone]) == ([x], 2)


def test_todas_las_referencias_del_archivo_valen_hoy(tables):
    files = {cp.place(x['from'])[0] for x in tables[0]['passages']}
    got = [cp.passages(f) for f in sorted(files)]
    assert sum(len(g) for g, _ in got) == len(tables[0]['passages']) and not any(n for _, n in got)


def test_las_fuentes_son_las_del_archivo(tables):
    assert tables[0]['sources'] == tables[1]['sources'] == cp.sources()


def test_compilado_y_python_dan_lo_mismo(few):
    spec = importlib.util.spec_from_file_location('ce_peyyala_py', cp.__file__)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module._COMPILED_MODULE is None
    assert _few(module) == few
