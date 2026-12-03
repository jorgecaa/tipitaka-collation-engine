#!/usr/bin/env python3
"""Tests of bjt and pali_script.

Run with `python3 -m pytest test_bjt.py -q`. Requires `bjt-roman/`; skip
with a warning if unavailable.

The decisive test, `test_la_transliteracion_coincide_con_el_convertidor_original`,
compares Python reimplementation with the BJT application's `pali-converter`.
Requires Node and the original converter, otherwise skipped; when run, this
is the guarantee that Roman-script text was not invented here.
"""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import json
import re
import os
import pathlib
import random
import shutil
import subprocess
import tempfile

import pytest

co = pytest.importorskip('collate')

import bjt
import foureditions.apparatus.sigla as sigla
from pali_script import to_roman

pytestmark = pytest.mark.skipif(
    not os.path.isdir(bjt.CORPUS),
    reason=f'falta {bjt.CORPUS}; constrúyelo con python3 build_bjt.py')

ROOT = pathlib.Path(__file__).resolve().parent.parent
# both downloaded from GitHub, independent of neighboring projects (2026-10-17)
ORIGINAL = str(_WorkspacePath(project_path('vendor')) / 'pali-converter' / 'index.js')
SOURCE = str(_WorkspacePath(project_path('bjt-fuente')) / 'public' / 'static' / 'text')


# ---------------------------------------------------------------- transliteration
def test_transliteracion_de_ejemplo():
    assert to_roman('එවං මෙ සුතං') == 'Evaṃ me sutaṃ'
    assert to_roman('එවං මෙ සුතං', capitalize=False) == 'evaṃ me sutaṃ'


def test_trampa_la_vocal_inherente_se_repone():
    """A Sinhala consonant alone sounds "ka"; Roman script must supply 'a'.
    Otherwise `ක` becomes 'k', making text unreadable."""
    assert to_roman('ක', capitalize=False) == 'ka'
    assert to_roman('ක්ක', capitalize=False) == 'kka'      # virama: no vowel
    assert to_roman('කි', capitalize=False) == 'ki'        # dependent vowel


def test_trampa_las_vocales_largas_e_y_o_se_igualan():
    """Original converter maps ē→e and ō→o, indistinct in Pāli."""
    assert to_roman('ඒ', capitalize=False) == to_roman('එ', capitalize=False)


def test_texto_vacio_no_revienta():
    assert to_roman('') == ''
    assert to_roman(None) is None


@pytest.mark.skipif(not (shutil.which('node') and os.path.exists(ORIGINAL)
                         and os.path.isdir(SOURCE)),
                    reason='falta Node, el pali-converter original o el corpus fuente')
def test_la_transliteracion_coincide_con_el_convertidor_original():
    """Compare Python with BJT application's pali-converter on actual corpus
    text; require zero differences."""
    rng = random.Random(11)
    ficheros = sorted(f for f in os.listdir(SOURCE) if f.endswith('.json'))
    samples = []
    for f in rng.sample(ficheros, 8):
        d = json.load(open(os.path.join(SOURCE, f)))
        for pg in d['pages']:
            for e in pg.get('pali', {}).get('entries', []):
                if e.get('text', '').strip():
                    samples.append(e['text'])
    rng.shuffle(samples)
    samples = samples[:500]
    assert len(samples) > 100

    with tempfile.TemporaryDirectory() as tmp:
        ent, sal = os.path.join(tmp, 'in.json'), os.path.join(tmp, 'out.json')
        script = os.path.join(tmp, 'conv.mjs')
        open(ent, 'w').write(json.dumps(samples, ensure_ascii=False))
        open(script, 'w').write(
            f"import {{convert, Script}} from '{ORIGINAL}';\n"
            "import fs from 'fs';\n"
            f"const inp = JSON.parse(fs.readFileSync({ent!r}, 'utf-8'));\n"
            f"fs.writeFileSync({sal!r}, JSON.stringify("
            "inp.map(t => convert(t, Script.LATN, Script.SINH))));\n")
        subprocess.run(['node', script], check=True, capture_output=True)
        reference = json.load(open(sal))

    # Sole accepted difference: Sinhala `ැ`/`ඇ` (and `ෑ`/`ඈ`), occurring only
    # in manuscript sigla (`සී.පැවි`). Public pali-converter 1.2.0 leaves them
    # unconverted within Roman text; Jorge's `~/Apps/tipitaka.lk` copy uses
    # `æ`/`ǣ`, as does `pali_script`. Full-corpus measurement (2026-10-17):
    # 632 of 234,705 texts, all differing for this reason.
    ae = str.maketrans({'ැ': 'æ', 'ඇ': 'æ', 'ෑ': 'ǣ', 'ඈ': 'ǣ'})
    distinct = [(a, b, to_roman(a)) for a, b in zip(samples, reference)
                 if to_roman(a) != b.translate(ae)]
    assert distinct == [], f'{len(distinct)} de {len(samples)} difieren: {distinct[:2]}'


# ---------------------------------------------------------------- corpus
def test_hay_285_libros():
    bs = bjt.books()
    assert len(bs) == 285
    assert all(b.n_pages > 0 for b in bs)


def test_el_texto_ya_esta_en_romano():
    """No Sinhala characters may remain in the derived corpus."""
    t = bjt.text('dn-1', 2, 12)
    assert t and not any('඀' <= c <= '෿' for c in t)


def test_libro_por_nombre_y_error_si_no_existe():
    assert bjt.book('an-3').name == 'an-3'
    assert bjt.book('an-3.json').name == 'an-3'
    with pytest.raises(bjt.BJTError, match='no conozco'):
        bjt.book('zz-99')


def test_titulo_deducido_de_los_encabezados():
    """Format lacks titles: infer from printed headings, excluding the piṭaka
    name repeated across hundreds of books."""
    assert bjt.book('dn-1').title.startswith('Dīghanikāyo')
    assert 'Brahmajāla' in bjt.book('dn-1').title
    assert not bjt.book('dn-1').title.startswith('Suttantapiṭake')


def test_trampa_las_paginas_no_empiezan_en_1():
    """Printed leaves: page 1 is usually an absent title page."""
    assert bjt.book('an-3').first_page == 196
    assert list(bjt.pages('an-3'))[0].page_no == 196


def test_pagina_con_texto_y_notas():
    p = bjt.at('an-3:264')
    assert p is not None and p.book == 'an-3' and p.page_no == 264
    assert 'bhikkhave' in p.text
    assert p.footnotes


def test_pagina_inexistente_devuelve_none():
    assert bjt.page('an-3', 99999) is None
    assert bjt.at('an-3:99999') is None


def test_recorrido_acotado():
    assert [p.page_no for p in bjt.pages('an-3', 200, 204)] == [200, 202, 204]


def test_trampa_la_paginacion_avanza_de_dos_en_dos():
    """BJT pages are LEAVES numbered on one side, advancing by two. Iterating
    by one returns None for half the positions."""
    for b in bjt.books()[:20]:
        nums = [p.page_no for p in bjt.pages(b.name)]
        assert {nums[i + 1] - nums[i] for i in range(len(nums) - 1)} == {2}, b.name


def test_el_cuerpo_no_incluye_los_titulos():
    p = bjt.at('dn-1:2')
    assert 'Brahmajālasuttaṃ' in p.headings
    assert 'Brahmajālasuttaṃ' not in p.text
    assert all(e.is_body for e in p.entries if e.text and e.text in p.text.split('\n'))


# ---------------------------------------------------------------- markup
def test_clean_quita_el_marcado_y_conserva_la_palabra():
    assert bjt.clean('**Sāvatthiyaṃ** viharati') == 'Sāvatthiyaṃ viharati'
    assert bjt.clean('##x## __y__ ~~z~~') == 'x y z'


def test_clean_y_las_llamadas_del_aparato():
    """Braces are calls attached to annotated words; remove them or retain
    as anchors."""
    assert bjt.clean('viharati{1} tattha') == 'viharati tattha'
    assert bjt.clean('viharati{1} tattha', keep_anchors=True) == 'viharati{1} tattha'


def test_clean_convierte_el_salto_forzado():
    assert bjt.clean('a↴b') == 'a\nb'


# ---------------------------------------------------------------- search
def test_busqueda_literal_y_regex():
    hits = bjt.search('Evaṃ me sutaṃ', name='dn-1', limit=3)
    assert hits and all(h.book == 'dn-1' for h in hits)
    assert bjt.search(r'bhikkhav[eo]', name='an-3', limit=2, regex=True)


def test_busqueda_sin_resultados():
    assert bjt.search('zzzqqxx', name='dn-1') == []


# ------------------------------------------------- project integration
@pytest.mark.skipif(not os.path.exists(_WorkspacePath(project_path('foureditions.json'))),
                    reason='falta foureditions.json')
def test_todos_los_localizadores_bjt_del_proyecto_resuelven():
    """All 4,712 table `bjt_loc` values must identify existing pages."""
    us = co._units()            # cached: see `collate._TABLA`
    locations = [(u['bjt']['file'], u['bjt'].get('page'))
            for u in us if u.get('bjt', {}).get('file')]
    assert len(locations) > 4000
    failures = [f'{f}:{p}' for f, p in locations
              if p is not None and bjt.page(f, p) is None]
    assert failures == [], f'{len(failures)} localizadores sin página: {failures[:5]}'


# ------------------------------------------------- BJT apparatus
def test_la_llamada_va_pegada_a_la_palabra_que_anota():
    """BJT directly supplies position: `vyāpādo{1}` needs neither inference
    nor estimation. Manually checked against Aṅguttara I p. 6."""
    p = bjt.page('an-1', 6)
    ap = {n.numero: n for n in p.apparatus}
    # Count in RETURNED text, the coordinate system of `palabra`: initial
    # `[sāvatthinidānaṃ]` is omitted since 2026-10-10; counting raw text
    # would shift positions by one.
    words = p.text.split()
    expected = {'1': 'vyāpādo', '2': 'thinamiddhaṃ', '3': 'vijambhikā'}
    for num, word in expected.items():
        assert words[ap[num].palabra - 1] == word, (
            f'la nota {num} no cae sobre {word}')


def test_es_el_unico_aparato_que_declara_sobre_las_otras_tres():
    """Burmese and Thai apparatuses report only on PTS; BJT names all three
    editions, alone enabling anchoring toward our Burmese base."""
    assert set(bjt.EDITION.values()) == {'vri', 'se', 'pts'}
    (lec, eds), = [x for n in bjt.page('an-1', 6).apparatus
                   for x in n.ediciones if n.numero == '1']
    # Lowercase through `pali_norm.lectura`: Jayanti capitalizes (`Byāpādo`),
    # whereas the comparison apparatus uses lowercase. Previously returned
    # in raw notation.
    assert lec == 'byāpādo' and set(eds) == {'vri', 'se'}


def test_el_glosario_se_lee_de_la_notacion_y_se_translitera():
    """All 75 Sinhala sigla reside in `ce-apparatus-sigla.json`, transliterated
    with the corpus converter: one source of truth, no manual copying."""
    s = bjt.siglas()
    assert len(s) > 60
    assert 'machasaṃ' in s and 'Chaṭṭhasaṅgāyana' in s['machasaṃ'][2]
    assert 'sī.pævi' in s          # palm-leaf manuscript with library identity


def test_la_nota_sin_guion_no_se_inventa_una_lectura():
    """"Machasaṃ natthi" declares absence in Chaṭṭhasaṅgāyana, not a reading:
    retain sigla with an empty reading."""
    num, readings = bjt.parse_note('1. Machasaṃ natthi.')
    assert num == '1' and readings[0][0] == ''
    assert 'machasaṃ' in readings[0][1]
    # leave editorial prose without sigla uninterpreted
    assert bjt.parse_note('*. Vīmaṃsitabbaṃ.') == ()


# ------------------------------------------------- siglum classification
def test_las_setenta_y_cinco_siglas_estan_clasificadas():
    """Every siglum must classify; otherwise citation would be blind."""
    s = bjt.siglas()
    if not s:
        pytest.skip('sin ce-apparatus-sigla.json')
    assert len(s) == 75
    sin = [k for k in s if bjt.clase(k) == 'desconocida']
    assert sin == [], f'{sin} sin clasificar'


def test_lo_que_remite_a_otra_obra_no_es_testigo():
    """Thirteen sigla referencing other canonical works —444 notes— identify
    parallel locations, not readers. Treating them as witnesses invents
    unsupported reading attributions."""
    if not bjt.siglas():
        pytest.skip('sin ce-apparatus-sigla.json')
    for siglum in ('the', 'therī', 'dhammapada', 'jātaka', 'visu', 'mava'):
        assert bjt.clase(siglum) == 'otra obra'
        assert not bjt.is_witness(siglum), siglum
    # qualifiers describe reading categories, not readers
    for siglum in ('katthaci', 'sabbattha', 'kesuci', 'bahūsu'):
        assert bjt.clase(siglum) == 'calificador'
        assert not bjt.is_witness(siglum), siglum
    # likewise commentaries: aṭṭhakathā glosses rather than transmits text
    for siglum in ('aṭṭhakathā', 'a.nid', 'a.the', 'a.pu'):
        assert not bjt.is_witness(siglum), siglum
    # established witnesses in both forms
    assert bjt.is_witness('machasaṃ') and bjt.clase('machasaṃ') == 'edición impresa'
    assert bjt.is_witness('sī.pævi') and bjt.clase('sī.pævi') == 'manuscrito'


def test_la_sigla_filologica_nombra_a_los_testigos_y_a_nadie_mas():
    """`Cᵉ` denotes Buddha Jayanti alone; fourteen other Sinhala printed
    editions and sixteen manuscripts fit without collision because `ᵉ`
    is a superscript-slot value, not a separate mark."""
    if not bjt.siglas():
        pytest.skip('sin ce-apparatus-sigla.json')
    assert bjt.visual_siglum('bujamu')[0] == 'Cᵉ'
    assert bjt.visual_siglum('machasaṃ')[0] == 'Bᵉ'
    assert bjt.visual_siglum('pts')[0] == 'Eᵉ'
    assert bjt.visual_siglum('syā')[0] == 'Sᵉ'
    assert bjt.visual_siglum('sī.pævi')[0] == 'Cˢᵖ'   # Ms. Pelmadulla
    assert bjt.visual_siglum('hemu')[0] == 'Cʰ'       # Hewawitarana
    assert bjt.visual_siglum('sīmu5')[0] == 'Cˢ₅'     # digit as subscript
    # non-witnesses receive no witness-like siglum
    for siglum in ('the', 'katthaci', 'ho', 'uddāna', 'aṭṭhakathā', 'a.nid'):
        assert bjt.visual_siglum(siglum) is None, siglum
    # distinct witnesses never share sigla, which would merge them
    vistas = {}
    for k in bjt.siglas():
        v = bjt.visual_siglum(k)
        if v:
            assert v[0] not in vistas, f'{k} y {vistas.get(v[0])} comparten {v[0]}'
            vistas[v[0]] = k
    assert len(vistas) == 40


def test_el_comentario_es_un_sufijo_del_testigo_no_un_testigo():
    """`Bᵉ-a` and `Bᵉ-ṭ` denote Burmese aṭṭhakathā and ṭīkā: witness suffixes,
    like Thai porāṇa `-p`. An unattached commentary without an edition
    identifies no witness and receives no siglum."""
    if not bjt.siglas():
        pytest.skip('sin ce-apparatus-sigla.json')
    assert bjt.visual_siglum('machasaṃ', 'com')[0] == 'Bᵉ-a'
    assert bjt.visual_siglum('machasaṃ', 'sub')[0] == 'Bᵉ-ṭ'
    assert bjt.visual_siglum('bujamu', 'com')[0] == 'Cᵉ-a'
    assert bjt.visual_siglum('sīmu5', 'com')[0] == 'Cˢ₅-a'
    # a suffix requires a witness to qualify
    assert bjt.visual_siglum('aṭṭhakathā', 'com') is None
    # invent no undefined suffix
    with pytest.raises(sigla.SiglumError, match='sufijo desconocido'):
        bjt.visual_siglum('machasaṃ', 'tika')


def test_las_siglas_anidadas_se_pueden_volver_a_separar():
    """Nineteen sigla prefix others —`Cˢ` versus `Cˢʳ`, `Cˢᵖ`, `Cˢ₁`…—,
    potentially making nesting (`SᵉB₂`) ambiguous. **No siglum contains an
    internal capital**; every siglum starts with its region capital, so
    splitting at capitals works. Current tables happen to satisfy this,
    not by construction; this test enforces the invariant."""
    if not bjt.siglas():
        pytest.skip('sin ce-apparatus-sigla.json')
    todas = [bjt.visual_siglum(k)[0] for k in bjt.siglas() if bjt.visual_siglum(k)]
    todas += [bjt.visual_siglum(k, t)[0] for k in ('machasaṃ', 'bujamu', 'hemu')
              for t in ('com', 'sub')]
    for v in todas:
        assert v[0].isupper() and v[0] in bjt.REGION, v
        assert not any(c.isupper() and c.isascii() for c in v[1:]), v
    # nested sigla split unambiguously
    nested = bjt.visual_siglum('bujamu')[0] + bjt.visual_siglum('sīmu5')[0]
    assert re.findall(r'[A-Z][^A-Z]*', nested) == ['Cᵉ', 'Cˢ₅']


def test_cada_cingalesa_de_la_serie_conserva_su_nombre():
    """`Cˢ₅` and `Cˢ₁₁` share a visual series but distinct editor/year names.
    Otherwise all eleven read "Edición cingalesa", indistinguishable.
    They are editions, not volumes: `sīmu10` and `sīmu11` are Mahāniddesa
    in 1916 and 1933."""
    if not bjt.siglas():
        pytest.skip('sin ce-apparatus-sigla.json')
    assert '1910' in bjt.visual_siglum('sīmu1')[1]
    assert '1916' in bjt.visual_siglum('sīmu10')[1]
    assert '1933' in bjt.visual_siglum('sīmu11')[1]
    assert bjt.visual_siglum('sīmu')[1] == 'Edición cingalesa'   # series
    # all forty witnesses have distinct names, identifying entries when
    # notation shares a series
    names = [bjt.visual_siglum(k)[1] for k in bjt.siglas() if bjt.visual_siglum(k)]
    assert len(names) == len(set(names)) == 40


def test_el_comentario_es_citable_sin_ser_testigo():
    """Fourteen commentaries belong to Hewavitarne (`Cʰ-a`), the sole Sinhala
    commentary edition available. Both citable and NOT witnesses, requiring
    separate resolution."""
    if not bjt.siglas():
        pytest.skip('sin ce-apparatus-sigla.json')
    for siglum in ('aṭṭhakathā', 'a.nid', 'a.dhasaṃ', 'a.aṅgu'):
        visual, name, _region = bjt.commentary_siglum(siglum)
        assert visual == 'Cʰ-a', siglum
        assert name and not bjt.is_witness(siglum), siglum
    # each retains its own name, distinctions absent from the siglum
    assert 'Saddhammapajjotikā' in bjt.commentary_siglum('a.nid')[1]
    assert 'Atthasālinī' in bjt.commentary_siglum('a.dhasaṃ')[1]
    # `a.pu` is a qualifier, not a specific consultable commentary
    assert bjt.commentary_siglum('a.pu') is None
    assert bjt.clase('a.pu') == 'calificador'
    # exclude non-commentaries from this entry point
    for siglum in ('machasaṃ', 'the', 'sī.pævi', 'katthaci'):
        assert bjt.commentary_siglum(siglum) is None, siglum


def test_solo_son_edicion_nuestra_las_que_tenemos():
    """`EDITION` identifies texts this project HOLDS, not all printed editions.
    Cambodian and Nāgarī are editions but unavailable; deliberately exclude
    Jayanti self-citation `bujamu` too."""
    if not bjt.siglas():
        pytest.skip('sin ce-apparatus-sigla.json')
    assert bjt.EDITION == {'machasaṃ': 'vri', 'syā': 'se',
                           'syā.pā': 'se', 'pts': 'pts'}
    for siglum in ('kām', 'nāgā', 'bujamu'):
        assert bjt.clase(siglum) == 'edición impresa'
        assert siglum not in bjt.EDITION, siglum


# ------------------------------------------------- corpus encapsulation
def test_el_corpus_solo_se_lee_desde_el_modulo_bjt():
    """Project rule: only bjt.py reads bjt-roman/; only build_bjt.py reads
    the original Sinhala corpus."""
    from conftest import access_source
    intruders = [f.name for f in map(_WorkspacePath, code_files('*.py'))
                if f.name not in ('bjt.py', 'test_bjt.py', 'conftest.py', 'build_bjt.py')
                and access_source(f.read_text(), 'bjt-roman')]
    assert intruders == [], f'{intruders} lee(n) el corpus por su cuenta; usa el módulo bjt'


# ------------------------------------------- edition's own index
def test_el_arbol_situa_hasta_la_entrada_no_solo_la_pagina():
    """BJT application's `bjt-tree.json` pairs `[page, entry]` locate nodes
    WITHIN pages, finer than previous project locators and supplying unit
    trimming boundaries."""
    a = bjt.tree()
    if not a:
        pytest.skip('falta bjt-tree.json')
    assert len(a) == 16355
    name, level, fich, pag, ei = a['an-2-1-1']
    assert (fich, pag) == ('an-2', 96)          # Duka starts here
    assert isinstance(ei, int)
    assert 'Vassūpanāyikāvaggo' in (bjt.at_tree('an-2-1-1') or '')


def test_el_indice_de_pagina_del_arbol_es_relativo_y_se_convierte():
    """Tree pages are zero-based within each file; corpus pages follow print,
    advancing by two from the book's first page. Without conversion,
    locations collapse onto each book's opening pages."""
    a = bjt.tree()
    if not a:
        pytest.skip('falta bjt-tree.json')
    for key in ('mn-1-1-1', 'sn-1-1-1-1', 'an-3-1-1-1'):
        _n, _l, fich, pag, _e = a[key]
        b = bjt.book(fich)
        assert b.first_page <= pag <= b.last_page, key
        assert bjt.page(fich, pag) is not None, key


def test_la_tabla_y_el_arbol_ya_coinciden_donde_no_coincidian():
    """Originally captured a defect: tree Duka-nipāta began in `an-2`, but
    table AN 2.1/2.2/2.3 pointed to `an-1:86` within Ekaka, prompting index
    investigation.

    Rebuilt locators now agree with the index. Retain the original example
    to detect recurrence rather than deleting the test."""
    a = bjt.tree()
    if not a or not os.path.exists(_WorkspacePath(project_path('foureditions.json'))):
        pytest.skip('faltan datos')
    assert a['an-2-1-1'][2] == 'an-2'
    import json as _j
    u = _j.load(open(_WorkspacePath(project_path('foureditions.json'))))
    for unit_id in ('AN 2.1', 'AN 2.2', 'AN 2.3'):
        x = next(y for y in u if y['id'] == unit_id)
        assert x['bjt']['file'] == 'an-2', unit_id
        assert 'bjt:índice' in (x.get('flags') or []), unit_id


def test_la_capa_de_correcciones_se_aplica_al_leer_y_no_toca_el_corpus(tmp_path, monkeypatch):
    """Apply the layer on reading (Jorge, 2026-10-18) only if original text
    matches; count existing corrections as incorporated; skip other changes.
    `sin_capa` returns unchanged corpus text."""
    import json as _json
    p = bjt.page('kn-thag', 10, sin_capa=True)
    seq = next(i for i, e in enumerate(p.entries) if 'nettikā' in e.text)
    before = p.entries[seq].text
    layer = tmp_path / 'capa.json'
    layer.write_text(_json.dumps({'correcciones': [
        {'archivo': 'kn-thag', 'pagina': 10, 'seq': seq, 'antes': before,
         'despues': before.replace('nettikā', 'nettika')},
        {'archivo': 'kn-thag', 'pagina': 10, 'seq': 0, 'antes': 'no es esto', 'despues': 'x'}]}))
    monkeypatch.setattr(bjt, 'LAYER', str(layer))
    monkeypatch.setattr(bjt, 'DHP_LAYER', str(tmp_path / 'sin-dhp.json'))     # exclude Dhammapada layer
    monkeypatch.setattr(bjt, 'DN_LAYER', str(tmp_path / 'sin-dn.json'))       # likewise Dīgha
    monkeypatch.setattr(bjt, 'MN_LAYER', str(tmp_path / 'sin-mn.json'))       # likewise Majjhima
    monkeypatch.setattr(bjt, 'SENT_LAYER', str(tmp_path / 'sin-env.json'))  # likewise already submitted corrections
    monkeypatch.setattr(bjt, 'MN_ALONE_LAYER', str(tmp_path / 'sin-mns.json'))  # likewise /ce-sola-mn
    monkeypatch.setattr(bjt, 'AN_ALONE_LAYER', str(tmp_path / 'sin-ans.json'))  # likewise /ce-sola-an
    monkeypatch.setattr(bjt, 'KN_ALONE_LAYER', str(tmp_path / 'sin-kns.json'))  # likewise /ce-sola-kn
    monkeypatch.setattr(bjt, 'SN_ALONE_LAYER', str(tmp_path / 'sin-sns.json'))  # likewise /ce-sola-sn
    monkeypatch.setattr(bjt, 'KN2_ALONE_LAYER', str(tmp_path / 'sin-kn2s.json'))  # likewise /ce-sola-kn2
    monkeypatch.setattr(bjt, 'VIN_ALONE_LAYER', str(tmp_path / 'sin-vins.json'))  # likewise /ce-sola-vin
    monkeypatch.setattr(bjt, 'ABH_ALONE_LAYER', str(tmp_path / 'sin-abhs.json'))  # likewise /ce-sola-abh
    bjt._layer.cache_clear()
    bjt._pages.cache_clear()
    try:
        assert 'nettika ' in bjt.page('kn-thag', 10).entries[seq].text
        assert bjt.page('kn-thag', 10, sin_capa=True).entries[seq].text == before
        assert bjt.page('kn-thag', 10).entries[0].text == p.entries[0].text   # mismatch: do not apply
        e = bjt.layer_state()
        assert e['aplicadas'] == 1 and e['no_casan'] == ['kn-thag:10:0'] and not e['incorporadas']
    finally:
        bjt._layer.cache_clear()
        bjt._pages.cache_clear()


def test_la_correccion_del_dhammapada_esta_en_el_corpus():
    """`revision-bjt/dhp-capa.json` (Jorge, 2026-10-23) corrected verse 221 `sabbamatikkameyye`
    → `sabbamatikkameyya`; tipitaka.lk took it (commit 5365020) and the layer was emptied of it
    (Jorge, 2026-11-23): the corpus itself reads it, with and without the layers."""
    for t in (bjt.page('kn-dhp', 80).text, bjt.page('kn-dhp', 80, sin_capa=True).text):
        assert 'sabbamatikkameyya' in t and 'sabbamatikkameyye' not in t


def _read_with_layer(tmp_path, monkeypatch, atributo, file, pagina, seq, before, after):
    """`bjt` entry output with a fabricated layer at `atributo`, and without
    it. Dīgha/Majjhima layers emptied on 2026-11-09 after tipitaka.lk adopted
    submissions; ensure their paths remain read."""
    import json as _json
    layer = tmp_path / 'capa.json'
    layer.write_text(_json.dumps({'correcciones': [
        {'archivo': file, 'pagina': pagina, 'seq': seq, 'antes': before, 'despues': after}]}))
    monkeypatch.setattr(bjt, atributo, str(layer))
    bjt._layer.cache_clear()
    bjt._pages.cache_clear()
    try:
        return (bjt.page(file, pagina).entries[seq].text,
                bjt.page(file, pagina, sin_capa=True).entries[seq].text)
    finally:
        monkeypatch.undo()
        bjt._layer.cache_clear()
        bjt._pages.cache_clear()


def test_la_capa_del_digha_se_aplica_al_leer(tmp_path, monkeypatch):
    """Read and apply `revision-bjt/dn-capa.json` to fabricated dn-3 p. 108
    input; the change exists only in this layer."""
    p = bjt.page('dn-3', 108, sin_capa=True)
    seq = next(i for i, e in enumerate(p.entries) if 'gaṇake mahāmatte' in e.text)
    before = p.entries[seq].text
    con, sin = _read_with_layer(tmp_path, monkeypatch, 'DN_LAYER', 'dn-3', 108, seq, before,
                             before.replace('gaṇake mahāmatte', 'gaṇeka mahāmatte'))
    assert 'gaṇeka mahāmatte' in con and 'gaṇake mahāmatte' not in con
    assert sin == before


def test_la_capa_del_majjhima_se_aplica_al_leer(tmp_path, monkeypatch):
    """Read and apply `revision-bjt/mn-capa.json` with two fabricated changes
    in mn-1-3 p. 320's entry, present only in the layer."""
    before = bjt.page('mn-1-3', 320, sin_capa=True).entries[3].text
    assert 'tūlinī' in before and 'tūliniṃ' in before
    con, sin = _read_with_layer(tmp_path, monkeypatch, 'MN_LAYER', 'mn-1-3', 320, 3, before,
                             before.replace('tūlinī', 'tulinī').replace('tūliniṃ', 'tuliniṃ'))
    assert 'tulinī' in con and 'tuliniṃ' in con and 'tūlinī' not in con
    assert sin == before


def test_el_hueco_del_indice_del_bjt_no_corre_el_enlace_del_anguttara():
    """D3 (2026-10-26): BJT index jumps `an-4-3-1-5` → `an-4-3-1-7`.
    Without a placeholder, nipāta-4 leaf n mapped sutta n+1 from AN 4.106
    to the end."""
    import foureditions.alignment.bjt_link as eb
    v = eb._by_group('an')[4]
    assert v[105][0] == 'an-4-3-1-6' and v[105][1] is None
    assert v[106][0] == 'an-4-3-1-7'                       # AN 4.107
    assert eb.site('AN 4.106') == (None, None)            # no own leaf: invent none
    assert eb.site('AN 4.129')[0][:4] == ('ආනන්දච්ඡරියසුත්තං', 1, 'an-4-3', 254)


def test_el_desfase_del_anguttara_5_se_corrige_desde_la_5_183():
    """AN 5.182 lacks a BJT index leaf; from 5.183 onward, unit n maps leaf
    n+1 (measured by title and text)."""
    import foureditions.alignment.bjt_link as eb
    assert eb.site('AN 5.182') == (None, None)
    v = eb._by_group('an')[5]
    assert eb.site('AN 5.190')[0] == v[190][1]
    assert eb.site('AN 5.181')[0] == v[180][1]


def test_dos_capas_sobre_la_misma_entrada_se_aplican_las_dos():
    """2026-10-28: MN III p. 32, entry 2 has corrections in `mn-capa.json`
    (`Ahamaññattra`) and `mn-ce-sola-capa.json` (`aññattra vedanāya`);
    the latter previously overwrote the former."""
    import pytest
    import bjt
    before = 'Ahamaññattra rūpā aññattra vedanāya'
    assert bjt._junta((before, 'Ahamaññatra rūpā aññattra vedanāya'),
                      (before, 'Ahamaññattra rūpā aññatra vedanāya'), 'x') == \
        'Ahamaññatra rūpā aññatra vedanāya'
    with pytest.raises(ValueError):
        bjt._junta((before, 'Ahamaññatra rūpā aññattra vedanāya'),
                   (before, 'Ahamaññātra rūpā aññattra vedanāya'), 'x')


def test_la_raya_horizontal_de_tipitaka_lk_no_es_texto():
    p = bjt.page('vp-prj-2-3', 204)
    assert '<hr' not in p.text and 'hr' not in p.text.split()
    assert p.entries[9].text == '' and 'Tīhākārehi' in p.entries[10].text
