#!/usr/bin/env python3
"""Tests of the vri module.

Run with `python3 -m pytest test_vri.py -q`. Requires `vri-xml/`; if absent,
skip with a warning.

Tests named with "trampa" cover VRI XML pitfalls; failure means loss of
protection against actual format defects.
"""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import json
import os
import pathlib

import pytest

import vri

pytestmark = pytest.mark.skipif(
    not os.path.isdir(vri.CORPUS),
    reason=f'falta {vri.CORPUS}; cópialo desde ../vri-pdf/tipitaka-vri/romn')

ROOT = pathlib.Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- corpus
def test_hay_61_ficheros_solo_del_tipitaka():
    fs = vri.files()
    assert len(fs) == 61
    assert all(f.filename.endswith(('.mul.xml', 'm.nrf.xml')) for f in fs)
    split = {}
    for f in fs:
        split[f.pitaka] = split.get(f.pitaka, 0) + 1
    assert split == {'Vinaya': 5, 'Sutta': 43, 'Abhidhamma': 13}


def test_el_visuddhimagga_y_los_comentarios_quedan_fuera():
    """`e01*` is Visuddhimagga, outside Tipiṭaka; att/tik/nrf are also excluded."""
    names = {f.name for f in vri.files()}
    assert not any(n.startswith('e') for n in names)
    assert not any(os.path.exists(os.path.join(vri.CORPUS, x))
                   for x in ('s0201a.att.xml', 'e0101n.mul.xml'))


def test_trampa_el_xml_es_utf16():
    """UTF-8 decoding yields garbage; incorrect encoding makes Pāli unreadable."""
    with open(vri.file('s0201m').path, 'rb') as fh:
        raw = fh.read(2)
    assert raw == b'\xff\xfe', 'el fichero ya no empieza por el BOM de UTF-16LE'
    assert 'Evaṃ me sutaṃ' in vri.at('s0201m:1').text


def test_fichero_desconocido_da_error():
    with pytest.raises(vri.VRIError, match='no conozco'):
        vri.file('zzz99m')


def test_corpus_ausente_da_error_explicativo(monkeypatch):
    monkeypatch.setattr(vri, 'CORPUS', '/no/existe/vri-xml')
    vri.files.cache_clear()
    with pytest.raises(vri.VRIError, match='prepara.sh'):
        vri.files()
    vri.files.cache_clear()


# ---------------------------------------------------------------- passages
def test_pasaje_conocido():
    p = vri.at('s0201m:1')
    assert p.number == '1' and p.file == 's0201m'
    assert p.text.startswith('Evaṃ me sutaṃ')
    assert 'Mūlapariyāyavaggo' in ' '.join(p.heads)


def test_trampa_el_numero_etiqueta_un_pasaje_no_un_parrafo():
    """Unnumbered `<p>` elements following numbered ones belong to that passage;
    retaining only the first silently truncates it."""
    p = vri.at('s0201m:2')
    assert len(p.blocks) > 1
    assert 'Āpaṃ āpato' in p.text          # in the second, unnumbered <p>


def test_trampa_el_pasaje_en_verso_lleva_el_numero_en_un_p_vacio():
    """Verse `<p n=…>` is EMPTY; text lies in subsequent `<p rend=gatha…>`.
    Elementwise splitting leaves the passage without words."""
    p = vri.at('s0301m:19')
    assert p is not None and p.number == '19'
    assert 'Kacci' in p.text
    assert len(p.blocks) > 2               # several gāthā lines


def test_trampa_no_se_pierde_el_texto_que_abre_un_parrafo():
    """Mixed XML stores text before the first child and in tails. Skipping
    initial text loses openings of paragraphs not beginning with marks."""
    p = vri.at('s0201m:2')
    assert p.blocks[1].startswith('‘‘Āpaṃ')


def test_las_variantes_se_recogen_aparte_del_texto():
    p = vri.at('s0201m:2')
    assert p.notes and p.notes[0].startswith('paṭhaviṃ')
    assert 'paṭhaviṃ (sī.' not in p.text   # apparatus does not contaminate body text


def test_trampa_el_numero_de_parrafo_no_siempre_es_unico():
    """Jātaka and Apadāna restart numbering per section: s0513m's "1" identifies
    sixteen passages. Without a disambiguating page, return None rather
    than the first, correct only once in sixteen cases."""
    assert len(vri.candidates('s0513m', '1')) == 16
    assert vri.at('s0513m:1') is None
    assert len(vri.candidates('s0201m', '1')) == 1      # unique within the nikāyas
    assert vri.at('s0201m:1') is not None


def test_la_pagina_impresa_desambigua():
    p = vri.at('s0513m:1', page='1.0035')
    assert p is not None and p.number == '1'
    assert p.pages['M'] == '1.0035'
    assert vri.at('s0513m:1', page='9.9999') is None     # no match: invent nothing


def test_subnumeros_y_rangos_caen_al_pasaje_base():
    """'73.3' and '188-234' are foureditions forms absent from XML."""
    p = vri.paragraph('s0302m', '73.3')
    assert p is not None and p.number == '73'
    q = vri.paragraph('s0401m', '188-234')
    assert q is not None and q.number == '188'


def test_pasaje_inexistente_devuelve_none():
    assert vri.paragraph('s0201m', '999999') is None


def test_texto_corrido_de_un_fichero():
    t = vri.text('s0201m')
    assert len(t) > 100000 and 'Evaṃ me sutaṃ' in t


# ---------------------------------------------------------------- pages
def test_las_cuatro_paginaciones_conviven():
    """The same text carries Burmese, VRI, PTS and Thai page marks:
    the four foureditions `page_*` columns."""
    assert set(vri.EDITIONS) == {'M', 'V', 'P', 'T'}
    p = vri.at('s0201m:1')
    assert set(p.pages) == {'M', 'V', 'P', 'T'}
    for ed in vri.EDITIONS:
        assert sum(1 for _ in vri.pages('s0201m', ed)) > 100


def test_pagina_impresa_trae_texto():
    pg = vri.page('s0201m', '1.0001', ed='M')
    assert pg is not None and pg.text
    assert vri.page('s0201m', '1.1', ed='M').number == '1.0001'   # normalized


def test_pagina_inexistente_y_edicion_invalida():
    assert vri.page('s0201m', '9.9999', ed='M') is None
    with pytest.raises(vri.VRIError, match='desconocida'):
        vri.page('s0201m', '1.0001', ed='X')


def test_una_pagina_no_coincide_con_un_pasaje():
    """`<pb>` occurs WITHIN paragraphs, starting pages mid-sentence;
    elementwise page splitting is impossible."""
    pg = vri.page('s0201m', '1.0001', ed='M')
    assert not pg.text.startswith('Evaṃ')   # mark follows "Evaṃ "


# ---------------------------------------------------------------- search
def test_busqueda_literal_y_regex():
    hits = vri.search('sabbadhammamūlapariyāyaṃ', name='s0201m', limit=3)
    assert hits and hits[0].number == '1'
    assert vri.search(r'bhikkhav[eo]', name='s0201m', limit=2, regex=True)


def test_busqueda_sin_resultados():
    assert vri.search('zzzqqxx', name='s0201m') == []


# ------------------------------------------------- project integration
@pytest.mark.skipif(not os.path.exists(_WorkspacePath(project_path('foureditions.json'))),
                    reason='falta foureditions.json')
@pytest.mark.lento
def test_casi_todos_los_cst_ref_del_proyecto_resuelven():
    """foureditions `cst_ref` points to this XML. Page hints resolve 5,415 of
    5,469; others cite absent numbers after VRI corrections since table
    construction, or remain ambiguous even by page."""
    us = json.loads((_WorkspacePath(project_path('foureditions.json'))).read_text())
    absent = []
    for u in us:
        c = u.get('cst', {})
        if not c.get('paragraph'):
            continue
        pg = c.get('pages', {}).get('myanmar')
        hint = f"{pg['volume']}.{pg['page']:04d}" if pg else None
        if vri.paragraph(c['file'], c['paragraph'], page=hint) is None:
            absent.append(f"{c['file']}:{c['paragraph']}")
    assert len(absent) <= 54, (len(absent), absent[:10])


@pytest.mark.skipif(not os.path.exists(_WorkspacePath(project_path('foureditions.json'))),
                    reason='falta foureditions.json')
@pytest.mark.lento
def test_de_esas_ausentes_la_mayoria_esta_plegada_en_un_rango():
    """Some were not absent numbers: VRI folds consecutive passages into
    ranges, so table 618 lies within XML `617-621`. `rango=True` recovers
    40 of the 54."""
    us = json.loads((_WorkspacePath(project_path('foureditions.json'))).read_text())
    rescued = 0
    for u in us:
        c = u.get('cst', {})
        if not c.get('paragraph'):
            continue
        pg = c.get('pages', {}).get('myanmar')
        hint = f"{pg['volume']}.{pg['page']:04d}" if pg else None
        if vri.paragraph(c['file'], c['paragraph'], page=hint) is None and \
           vri.paragraph(c['file'], c['paragraph'], page=hint, rango=True):
            rescued += 1
    assert rescued >= 35, rescued


def test_el_rango_va_apagado_por_omision():
    """Enabling this resolves previously unresolved references, affecting
    `build_foureditions.py` quarantine; callers must request it."""
    assert vri.paragraph('s0303m', '618') is None
    assert vri.paragraph('s0303m', '618', rango=True).number == '617-621'
    # previously resolved references stay unchanged
    assert vri.paragraph('s0203m', '133').number == '133'
    assert vri.paragraph('s0203m', '133', rango=True).number == '133'


@pytest.mark.skipif(not os.path.exists(_WorkspacePath(project_path('foureditions.json'))),
                    reason='falta foureditions.json')
@pytest.mark.lento
def test_las_paginas_impresas_de_la_tabla_existen_en_el_xml():
    """Guard against lost trailing zeros.

    Decimal conversion mutilated 2,192 master-table page codes
    ('1.0250' → '1.025'); build_foureditions.py right-pads them. Verify
    against actual XML marks: all 21,036 four-edition pages must exist.
    Removing repair must fail this test.
    """
    us = json.loads((_WorkspacePath(project_path('foureditions.json'))).read_text())
    failures = []
    for u in us:
        c = u.get('cst', {})
        if not c.get('file'):
            continue
        try:
            vri.file(c['file'])
        except vri.VRIError:
            continue                       # file outside our copy
        for ed, key in (('M', 'myanmar'), ('V', 'vri'), ('P', 'pts'), ('T', 'thai')):
            pg = c.get('pages', {}).get(key)
            if pg and vri.page(c['file'], f"{pg['volume']}.{pg['page']:04d}", ed=ed) is None:
                failures.append((u['id'], ed, pg))
    assert failures == [], f'{len(failures)} páginas no existen en el XML: {failures[:5]}'


# ------------------------------------------------- corpus encapsulation
# Declared exceptions (Jorge, 2026-10-16), each justified:
#   colacionada.py    copies VRI XML and adds notes; requires raw bytes
#                     (UTF-16, CRLF) so removing notes restores the original
#                     byte for byte; the module returns normalized text.
#   relocaliza_vri.py reads headings (`<p rend="subhead">`) to propose paragraphs
#                     for mislinked rows; measurement and proposals only.
VRI_EXCEPTIONS = ('collated.py', 'relocate_vri.py')


def test_el_xml_solo_se_lee_desde_el_modulo_vri():
    """Project rule: read vri-xml/ only through vri.py."""
    from conftest import access_source
    assert access_source("open('vri-xml/s0201m.mul.xml')", 'vri-xml')
    assert not access_source('"""Lee vri-xml/ a través de vri."""', 'vri-xml')
    intruders = [f.name for f in map(_WorkspacePath, code_files('*.py'))
                if f.name not in ('vri.py', 'test_vri.py', 'conftest.py') + VRI_EXCEPTIONS
                and access_source(f.read_text(), 'vri-xml')]
    assert intruders == [], f'{intruders} lee(n) el XML por su cuenta; usa el módulo vri'


# ------------------------------------------------ locate annotated words
def _perturb(w, rng):
    """Transmission changes: vowel quantity, retroflexion, gemination."""
    CHANGES = [('a', 'ā'), ('ā', 'a'), ('i', 'ī'), ('ī', 'i'), ('u', 'ū'),
               ('ū', 'u'), ('ṭ', 't'), ('t', 'ṭ'), ('n', 'ṇ'), ('l', 'ḷ')]
    for _ in range(12):
        a, b = rng.choice(CHANGES)
        if a in w[1:]:
            i = w.index(a, 1)
            return w[:i] + b + w[i + len(a):]
    return w + w[-1]


def _fabricated_cases(n=300, seed=20260813):
    """Cases with annotated words KNOWN BEFOREHAND.

    Choose and perturb a word in real VRI text, knowing its index by
    construction. Place calls using the MEASURED distribution from 146 notes:
    on the word 70 % of the time, up to seven words later otherwise.
    """
    import random
    rng = random.Random(seed)
    dist = [0]*70 + [1]*10 + [2]*4 + [3]*3 + [4]*2 + [5]*2 + [6]*1 + [7]*3
    out = []
    for fich in ('s0201m', 's0102m'):
        for p in vri.paragraphs(fich):
            ws = p.text.split()
            if len(ws) < 40:
                continue
            for j in range(12, len(ws) - 12, 37):
                w = ws[j].strip(vri._BORDER)
                if len(w) < 5 or not w.isalpha():
                    continue
                d = rng.choice(dist)
                if j + d < len(ws):
                    out.append((ws, j, j + d + 1, _perturb(w, rng)))
                if len(out) >= n:
                    return out
    return out


def test_situa_la_nota_contra_una_verdad_conocida():
    """VRI does NOT attach calls to discussed words, placing them up to seven
    words later. Trusting calls achieves seven-in-ten accuracy; resolving
    annotated words reaches nearly all.

    Measure against fabricated truth: real-corpus checking would reuse the
    locator's own signal, not an independent measurement.
    """
    cases = _fabricated_cases()
    assert len(cases) > 100, 'muestra demasiado pequeña para medir'
    raw = sum(1 for _ws, ground_truth, call, _l in cases if call - 1 == ground_truth)
    is_ok = sum(1 for ws, ground_truth, call, lec in cases
               if vri.place_note(ws, call, ((lec, ('sī',)),)) == ground_truth)
    n = len(cases)
    assert raw / n < 0.80, 'la llamada cruda ya no es el problema que se midió'
    assert is_ok / n > 0.90, f'resolver la palabra acierta solo {is_ok}/{n}'
    assert is_ok > raw, 'resolver no mejora sobre no resolver'


def test_no_situa_la_nota_cuando_no_hay_a_quien_parecerse():
    """Falsifiable control: printed apparatus ASSERTS a claim; wrong-word
    notes look correct, the project's most costly documented failure.
    For readings unlike anything nearby, return None rather than guessing."""
    cases = _fabricated_cases(n=120)
    falsos = sum(1 for ws, _v, call, _l in cases
                 if vri.place_note(ws, call, (('qqxzwkkvv', ('sī',)),))
                 is not None)
    assert falsos == 0, f'{falsos} notas situadas sobre una lectura ajena'


def test_la_llamada_cruda_se_conserva_junto_a_la_resuelta():
    """`palabra` records print; `annotated` is our inference. Store separately
    to preserve evidence."""
    p = next(x for x in vri.paragraphs('s0201m') if x.number == '177')
    n = next(x for x in p.apparatus if 'bahūpāyāsā' in x.texto)
    assert n.palabra == 5, 'la llamada de la edición no se toca'
    assert n.annotated == 3
    assert p.text.split()[n.annotated].strip(vri._BORDER) == 'bahupāyāsā'


def test_el_pasaje_sale_en_notacion_comun_y_el_crudo_sigue_ahi():
    """VRI supplies target notation, so conversion changes little but removes
    doubled quotes and formula/lemma separator dashes, previously counted
    as standalone words."""
    p = vri.paragraph('s0201m', '1')
    if p is None:
        pytest.skip('sin s0201m:1')
    assert '–' in p.crudo and '–' not in p.text
    assert len(p.text.split()) < len(p.crudo.split())
    # preserve case: printed text needs it intact
    assert p.text[:4] == p.crudo[:4]

