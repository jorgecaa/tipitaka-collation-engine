#!/usr/bin/env python3
"""Tests of the se module.

Run with `python3 -m pytest test_se.py -q`. Requires `Canonical/`; if absent,
skip with a warning rather than fail.

Tests named with "trampa" cover documented format pitfalls. Failure means
loss of protection against plausible but incomplete or incorrect text.
"""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import json
import os
import pathlib
import re

import pytest

import se

pytestmark = pytest.mark.skipif(
    not os.path.isdir(se.CORPUS),
    reason=f'falta {se.CORPUS}; cópialo desde ../tipitaka.rte/Canonical')

ROOT = pathlib.Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- corpus
def test_hay_45_volumenes_repartidos_por_pitaka():
    vs = se.volumes()
    assert len(vs) == 45
    assert [v.number for v in vs] == list(range(1, 46))
    split = {}
    for v in vs:
        split[v.pitaka] = split.get(v.pitaka, 0) + 1
    assert split == {'Vinaya': 8, 'Sutta': 25, 'Abhidhamma': 12}


@pytest.mark.lento
def test_el_total_de_paginas_es_el_que_declara_el_formato():
    """SE-FORMAT.md §8 specifies 21,926 canonical pages: control count for
    complete corpus coverage without page loss during splitting."""
    assert sum(len(se._pages(v.filename)) for v in se.volumes()) == 21926


@pytest.mark.lento
def test_la_paginacion_es_estricta_1_a_n_en_todos_los_volumenes():
    for v in se.volumes():
        assert sorted(se._pages(v.filename)) == list(range(1, v.last_page + 1)), v.filename


def test_corpus_ausente_da_error_explicativo(monkeypatch):
    monkeypatch.setattr(se, 'CORPUS', '/no/existe/Canonical')
    se.volumes.cache_clear()
    with pytest.raises(se.SEError, match='Cópialo|cópialo'):
        se.volumes()
    se.volumes.cache_clear()


def test_trampa_el_bom_no_se_cuela_en_el_texto():
    """Every file starts with BOM U+FEFF. Without utf-8-sig, the first line
    fails to match `page number: 001`."""
    assert '﻿' not in se._raw('09-Digha-1.txt')[0]
    assert se.page('D I', 1) is not None


# ---------------------------------------------------------------- volumes
def test_volumen_por_numero_fichero_o_siglum():
    a = se.volume(20)
    assert se.volume('20-Anguttara-1.txt') == a
    assert se.volume('A I') == a
    assert se.volume('a i') == a


def test_volumen_desconocido_da_error():
    with pytest.raises(se.SEError, match='no conozco'):
        se.volume('Z IX')


def test_trampa_ja_abarca_dos_volumenes():
    """Jātaka lacks a volume number and occupies two files, both paginated
    from 1: siglum-only lookup cannot resolve it."""
    with pytest.raises(se.SEError, match='abarca'):
        se.volume('Ja')


# ---------------------------------------------------------------- pages
def test_pagina_conocida_trae_texto_y_aparato():
    p = se.page('A I', 198)
    assert p.volume == 20 and p.page_no == 198
    assert 'jarūpanītassa' in p.text
    assert p.footnotes and p.footnotes[0].startswith('1 ')


def test_pagina_por_numero_o_por_siglum_son_la_misma():
    assert se.page(20, 198).text == se.page('A I', 198).text


def test_pagina_inexistente_devuelve_none():
    assert se.page('A I', 99999) is None


def test_recorrido_acotado_y_ordenado():
    assert [p.page_no for p in se.pages('D I', 10, 14)] == [10, 11, 12, 13, 14]


def test_texto_corrido_concatena_paginas():
    t = se.text('D I', 1, 5)
    assert t.count('\n') == 4


def test_trampa_una_nota_sigue_en_lineas_sin_marca():
    """The lines after a note are the note, not text (all the places read, 2026-12-28): on p. 79 the note tells
    what other books have, and the sentence of the page goes on in the next."""
    p, following = se.page(1, 79), se.page(1, 80)
    assert p.crudo.endswith('athakho vassakāro brāhmaṇo magadhamahāmatto')
    assert following.crudo.startswith('anattamano ahosi')
    crudas = [l.strip() for l in se._raw('01-Mahavibhanga-1.txt')[p.first_line - 1:p.last_line]]
    assert crudas.count('dārugahegaṇako āyasmantaṁ dhaniyaṁ kumbhakāraputtaṁ etadavoca harāpetha') == 1


def test_la_pagina_no_pierde_ninguna_linea_de_cuerpo():
    """Page text must contain all the lines before its notes, and none after."""
    for v in se.volumes()[:3]:
        for p in list(se._pages(v.filename).values())[:200]:
            body = []
            for l in (l.strip() for l in se._raw(v.filename)[p.first_line - 1:p.last_line]):
                if l.startswith('footnote:'):
                    break
                if l and not l.startswith('page number:') and not re.fullmatch(r'-{3,}', l):
                    body.append(l)
            assert p.crudo == ' '.join(body).strip()


# ---------------------------------------------------------------- locator
def test_localizador_de_foureditions():
    # `at` returns common notation: passage number `[492]`, belonging to the
    # edition's apparatus rather than Pāli, remains only in raw text.
    t = se.at('20-Anguttara-1.txt:5271-5296')
    assert not t.startswith('[492]')
    assert se.lines_of('20-Anguttara-1.txt:5271-5296')[0].startswith('[492]')
    assert 'brāhmaṇā' in t


def test_localizador_descarta_paginacion_y_aparato():
    t = se.at('20-Anguttara-1.txt:5261-5300')
    assert 'page number:' not in t and 'footnote:' not in t


def test_lineas_crudas_conservan_todo():
    crudas = se.lines_of('20-Anguttara-1.txt:5261-5300')
    assert any(l.startswith('page number:') for l in crudas)


def test_localizador_sin_lineas_da_error():
    with pytest.raises(se.SEError, match='sin líneas'):
        se.at('20-Anguttara-1.txt')


# ---------------------------------------------------------------- marks
def test_clean_quita_las_llamadas_de_nota():
    assert se.clean('jīvitamappamāyuṁ 1- jarūpanītassa') == 'jīvitamappamāyuṁ jarūpanītassa'
    assert se.clean('yamidha 3-4-5- vuccati') == 'yamidha vuccati'


def test_clean_conserva_los_numeros_de_pasaje():
    """[492] locates text; it is not layout."""
    assert '[492]' in se.clean('[492] 53 athakho')


def test_trampa_las_llamadas_van_separadas_por_espacio():
    """Format guarantees whitespace before calls; this test must detect
    any call attached to its word."""
    # RAW text: calls use edition notation, absent from `text`.
    t = ' '.join(p.crudo for p in se.pages('A I', 190, 200))
    assert re.findall(r'\s\d+(?:-\d+)*-(?!\d)', t)
    assert not re.findall(r'\w\d+-(?!\d)', t)


def test_llamadas_expanden_los_rangos():
    assert se.calls('a 1- b 3-4-5- c') == [1, 3, 4, 5]


def test_trampa_la_referencia_pts_anidada_del_patthana():
    """`(pts. pat (dkp), 100)` defeats naive `\\(pts\\.[^)]*\\)`, which stops
    at the first closing parenthesis and leaves spurious text."""
    assert se.strip_pts_refs('foo (pts. pat (dkp), 100) bar') == 'foo bar'
    assert se.pts_refs('x (pts. pat (tkp), 12) y') == ['(pts. pat (tkp), 12)']


def test_referencias_pts_incrustadas_se_extraen():
    # request citations as DATA: apparatus is not Pāli, so it is absent from
    # returned text and need not be extracted from raw text
    assert se.pts_citations('09-Digha-1.txt:1-200')[:2] == \
        ['(pts. d i, 2)', '(pts. d i, 3)']
    assert se.pts_citations(se.page('D I', 2)) == ['(pts. d i, 2)']


# ---------------------------------------------------------------- search
def test_busqueda_literal():
    hits = se.search('jarūpanītassa', vol='A I', limit=5)
    assert hits and all('jarūpanītassa' in h.line for h in hits)
    assert all(se.page(h.volume, h.page_no) is not None for h in hits)


def test_busqueda_con_regex():
    hits = se.search(r'bhagav[āa]\b', vol='D I', limit=3, regex=True)
    assert len(hits) == 3


def test_busqueda_sin_resultados():
    assert se.search('zzzqqxx', vol='D I') == []


# ---------------------------------------------------------------- references
@pytest.mark.parametrize('ref, vol, page_no', [
    ('(Se) A I 198', 20, 198),
    ('(Se) Vin I 1', 1, 1),
    ('(Se) Vin VIII 3', 8, 3),
    ('(Se) D II 5', 10, 5),
    ('(Se) S V 12', 19, 12),
    ('(Se) Khu VIII 4', 32, 4),
    ('(Se) Kv I 547', 37, 547),
    ('(Se) Paṭṭh VI 2', 45, 2),
    ('A I 198', 20, 198),                     # optional (Se) prefix
])
def test_referencias_de_pagina(ref, vol, page_no):
    r = se.parse_ref(ref)
    assert r.kind == 'page' and r.resolvable
    assert (r.volume, r.page_no) == (vol, page_no)
    assert se.page_for_ref(ref) is not None


def test_trampa_la_referencia_del_jataka_es_ambigua():
    r = se.parse_ref('(Se) Ja 120')
    assert r.kind == 'ambiguous'
    assert r.candidates == (27, 28)
    assert not r.resolvable
    assert se.page_for_ref('(Se) Ja 120') is None


def test_siglum_desconocido_y_referencia_vacia_no_revientan():
    assert se.parse_ref('(Se) Zz 4').kind == 'unknown'
    assert se.parse_ref('').kind == 'unknown'
    assert se.page_for_ref('') is None


# ------------------------------------------------- project integration
@pytest.mark.skipif(not os.path.exists(_WorkspacePath(project_path('foureditions.json'))),
                    reason='falta foureditions.json')
@pytest.mark.lento
def test_todas_las_referencias_del_proyecto_se_interpretan():
    """All Se references in foureditions.json must classify; page references
    must match their line locator's volume, two independent data points."""
    us = json.loads((_WorkspacePath(project_path('foureditions.json'))).read_text())
    rows = [(u['se']['ref'], u['se'].get('file'))
             for u in us if 'se' in u and u['se'].get('ref')]
    assert len(rows) > 6000

    unknown, discordant = [], []
    for ref, fichero in rows:
        for part in ref.split(' – '):
            r = se.parse_ref(part)
            if r.kind == 'unknown':
                unknown.append(part)
            elif r.resolvable:
                if fichero and se.volume(r.volume).filename != fichero:
                    discordant.append((part, fichero))
                elif se.page(r.volume, r.page_no) is None:
                    discordant.append((part, 'sin página'))
    assert unknown == []
    assert discordant == []


@pytest.mark.skipif(not os.path.exists(_WorkspacePath(project_path('foureditions.json'))),
                    reason='falta foureditions.json')
@pytest.mark.lento
def test_los_localizadores_del_proyecto_devuelven_texto():
    us = json.loads((_WorkspacePath(project_path('foureditions.json'))).read_text())
    locations = [f"{u['se']['file']}:{u['se']['lines']}"
            for u in us if 'se' in u and u['se'].get('lines')]
    assert len(locations) > 5000
    vacios = [l for l in locations if not se.at(l)]
    assert vacios == []


# ------------------------------------------------- Syāmaraṭṭha apparatus
def test_la_nota_se_situa_en_la_palabra_que_anota():
    """Read positions from edition calls —`āyūhāmi 1-`— with matching note
    numbers, without inference. Checked against print: Saṁyutta I p. 2's
    four notes concern `āyūhāmi`, `nivayhāmi`, `samanuñño`, `pamokkhaṁ`. The digital text has
    `nivuyhāmi`, corrected when it is read (`editorial/se/correcciones.json`)."""
    p = se.page('15-Samyutta-1.txt', 2)
    ap = {n.numero: n for n in p.apparatus}
    assert set(ap) == {'1', '2', '3', '4'}
    words = se.clean(p.text).split()
    # Common notation uses `ṃ`: printed `pamokkhaṁ` becomes `pamokkhaṃ`.
    # This test checks POSITION, which must
    # remain unchanged.
    expected = {'1': 'āyūhāmi', '2': 'nivayhāmi',
                '3': 'samanuñño', '4': 'pamokkhaṃ'}
    for num, word in expected.items():
        assert words[ap[num].palabra - 1] == word, (
            f'la nota {num} no cae sobre {word}')


def test_las_siglas_no_van_solo_delante_de_la_lectura():
    """The defect requiring three counts: "1 yu. reading-a. ma. reading-b."
    has TWO groups, each followed by its reading. Counting only sigla
    adjacent to the number discards half the apparatus."""
    (num, groups), = se.parse_note(
        '1 yu. yadā svāhaṁ āvuso āyūhāmi. ma. yadāhaṁ āyūhāmi.')
    assert num == '1'
    assert groups == (('yadā svāhaṁ āvuso āyūhāmi', ('yu',)),
                      ('yadāhaṁ āyūhāmi', ('ma',)))


def test_una_linea_puede_traer_varias_entradas():
    entries = se.parse_note('2 ma. yu. nibbuyhāmi. 3 sī. samanuññāto.')
    assert [n for n, _ in entries] == ['2', '3']


def test_la_prosa_del_editor_no_se_toma_por_una_lectura():
    """Some notes are commentary —"…tipi pāṭho dissati", "the reading… is
    also found"—, not variants. Without glossary sigla, leave uninterpreted
    rather than invent readings."""
    assert se.parse_note('1 sabbattha potthakesu licchaviyoti pāṭho dissati.') == ()


def test_el_glosario_es_el_de_esta_edicion_y_no_el_de_otra():
    """Concrete glossary distinction: `ka.` means manuscript evidence in
    Burmese, Cambodian here; Thai `yu.` (PTS) does not exist there."""
    assert 'yu' in se.SIGLAS and se.EDITION == {'yu': 'pts'}
    assert 'Kambūja' in se.SIGLAS['kaṁ']
    import vri
    assert vri.EDITION != se.EDITION, 'los glosarios no son intercambiables'


def test_el_concilio_sexto_no_esta_en_el_canon():
    """`cha.` would denote our Burmese base, but Syāmaraṭṭha (1925–28)
    predates the Sixth Council (1954–56). Of 22,191 source-corpus occurrences,
    22,190 belong to commentaries outside this project."""
    vistas = 0
    for v in se.volumes()[:6]:
        for p in se.pages(v.filename):
            for n in p.apparatus:
                for _, sigla in n.readings:
                    vistas += sum(1 for s in sigla if s == 'cha')
    assert vistas == 0


# ------------------------------------------------- notes over several lines
def test_the_lines_after_a_note_go_on_with_it(monkeypatch):
    lines = ('page number: 1', 'eko', 'footnote: 1 dve', 'tayo', 'footnote: 2 cattāro', 'pañca', '',
             'page number: 2', 'cha')
    monkeypatch.setattr(se, '_raw', lambda filename: lines)
    se._note_goes_on.cache_clear()
    try:
        assert se._note_goes_on('01-x.txt') == {3, 5}
    finally:
        se._note_goes_on.cache_clear()


def test_the_page_of_the_first_sermon_has_no_note_in_its_text():
    from foureditions.alignment import collate as c
    U = c._units()
    text = c.texts(U, c.locate(U, 'Vin IV.6'), {})['se']
    assert text and 'tatiyasāratthadīpanī' not in text


# ------------------------------------------------- corpus encapsulation
def test_el_corpus_solo_se_lee_desde_el_modulo_se():
    """Project rule: read Canonical/ only through se.py."""
    from conftest import access_source
    # detector must actually trigger, and only for access
    assert access_source("open('Canonical/09-Digha-1.txt')", 'Canonical')
    assert not access_source('"""Lee Canonical/ a través de se."""', 'Canonical')
    intruders = []
    for f in map(_WorkspacePath, code_files('*.py')):
        if f.name in ('se.py', 'test_se.py', 'conftest.py'):
            continue
        if access_source(f.read_text(), 'Canonical'):
            intruders.append(f.name)
    assert intruders == [], f'{intruders} lee(n) el corpus por su cuenta; usa el módulo se'
