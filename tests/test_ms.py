"""SuttaCentral Mahāsaṅgīti (`ms.py`)."""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import pytest

ms = pytest.importorskip('ms')
pn = pytest.importorskip('pali_norm')
pytestmark = pytest.mark.skipif(not ms.archivos(), reason='sin la copia ms-pli/')


def test_entrega_el_cuerpo_normalizado_sin_titulos_y_con_su_ordinal():
    segs = ms.segments('sn35.10')
    assert segs[0] == ('sn35.10:1.1', 'Rūpā, bhikkhave, aniccā atītānāgatā;')
    assert segs[-1] == ('sn35.10:1.15', 'Dasamaṃ.')           # retain sutta ending
    assert not any(':0.' in k for k, _ in segs)              # exclude heading
    assert all('ṁ' not in t for _, t in segs)                # VRI notation


def test_los_rotulos_de_seccion_no_son_texto():
    keys = {k for k, _ in ms.segments('dn10')}
    assert 'dn10:1.6.5.0' not in keys                      # «1. Sīlakkhandha»
    assert ms.is_text('dn2:1.1', '<p>{}') and not ms.is_text('dn2:1.0', '<h2>{}</h2>')
    assert not ms.is_text('x:1.1', "<p class='endsection'>{}</p>")
    assert ms.is_text('x:1.1', "<p class='endsutta'>{}</p></article>")


def test_la_unica_salida_cruda_es_la_declarada():
    raw = dict(ms.segments('sn35.10', raw=True))
    assert 'ṁ' in raw['sn35.10:1.2'] and 'ṁ' not in ms.texto('sn35.10')


def test_sus_marcas_de_abreviacion_son_suyas():
    assert pn.normalize('x (…) y', 'ms') == 'x …pe… y'       # specific to Mahāsaṅgīti
    assert pn.normalize('x (…) y', 'vri') != 'x …pe… y'      # not attributed to VRI
    assert pn.normalize('idaṁ…pe… vā', 'ms') == 'idaṃ…pe… vā'


def test_una_unidad_de_rango_se_compone_de_los_archivos_que_la_cubren():
    assert ms.of_unit('mn1') == ['mn1']
    assert ms.of_unit('no-existe1') == []


def test_la_marca_partida_entre_dos_segmentos_es_una():
    """`natthi ito bahiddhā … ` + `pe… ` (DN 1): no isolated `pe` remains."""
    import re
    t = ms.texto('dn1')
    assert not re.search(r'(^|\s)pe(\s|$|[.,;])', re.sub(r'…pe…', '', t))


def test_el_enlace_va_por_el_id_de_suttacentral_y_nunca_por_el_del_proyecto():
    """Keep numbering systems separate (Jorge, 2026-10-15): project "SN 35.35"
    is Upassaṭṭhasutta, SuttaCentral sn35.52. Without its own id, use the
    sole twin row sharing the VRI paragraph."""
    rows = [{'id': 'SN 35.35', 'cst': {'file': 's0304m', 'paragraph': '52'}},
             {'id': 'SN 35.52', 'cst': {'file': 's0304m', 'paragraph': '52'}, 'sc': {'id': 'sn35.52'}},
             {'id': 'SN 35.33', 'sc': {'id': 'sn35.33'}},
             {'id': 'X 1', 'cst': {'file': 'f', 'paragraph': '9'}}]
    assert ms.link(rows[0], rows) == (['sn35.52'], 'id de SuttaCentral de la fila gemela')
    assert ms.link(rows[1], rows)[0] == ['sn35.52']
    ids, como = ms.link(rows[2], rows)                    # within a range file
    assert ids == ['sn35.33-42'] and 'rango' in como
    assert ms.link(rows[3], rows)[0] == []


def test_la_comprobacion_lee_las_clausulas_del_ms_y_su_pagina_de_segmentos():
    """Phase 4: `verify.py`, through `xml_notes`, reads `Ms` as a witness
    siglum; its "page" contains segments around the cited segment."""
    import foureditions.apparatus.xml_notes as xml_notes
    assert xml_notes._clauses('Cᵉ Eᵉ Ms Sᵉ tenupasaṅkamiṃ') == [
        (e, False, 'Cᵉ Eᵉ Ms Sᵉ tenupasaṅkamiṃ') for e in ('Ce', 'Ee', 'Ms', 'Se')]
    p = xml_notes.ms_page('dn2:13.3')
    assert not p.get('falta') and 'kañcideva' in p['texto']
    assert xml_notes.ms_page('dn2:999.9').get('falta')


def test_el_thag_y_el_thig_estan_en_la_copia_y_se_enlazan_por_su_id():
    assert ms.hay('thag1.1') and ms.hay('thig1.1')
    assert 'Sīhānaṃ' in ms.texto('thag1.1')
    assert 'Sukhaṃ supāhi' in ms.texto('thig1.1')
    rows = [{'id': 'Thag 1.1', 'sc': {'id': 'thag1.1'}},
             {'id': 'Thig 1.1', 'sc': {'id': 'thig1.1'}}]
    assert ms.link(rows[0], rows) == (['thag1.1'], 'id de SuttaCentral')
    assert ms.link(rows[1], rows) == (['thig1.1'], 'id de SuttaCentral')


def test_una_cita_de_segmento_se_busca_en_el_archivo_que_la_agrupa():
    """`Ms="dhp1:1"` identifies a verse within `dhp1-20`: previously 38
    Mahāsaṅgīti claims (Dhp 20, AN 15, SN 3) were excluded from XML for
    "no page" (2026-10-23)."""
    import ms
    import foureditions.apparatus.xml_notes as xml_notes
    assert ms.file_of('dn1') == 'dn1' and ms.file_of('dhp1') == 'dhp1-20'
    assert ms.file_of('dhp1000') == ''
    p = xml_notes.ms_page('dhp1:1')
    assert not p.get('falta') and 'manopubbaṅgamā' in p['texto'].lower()


def test_the_text_among_the_header_lines_is_read():
    line = 'Ime kho panāyasmanto terasa saṅghādisesā dhammā uddesaṃ āgacchanti.'
    for titles in (False, True):
        read = dict(ms.segments('pli-tv-bu-vb-ss1', con_rotulos=titles))
        assert read['pli-tv-bu-vb-ss1:0.5'] == line
        assert 'pli-tv-bu-vb-ss1:0.3' not in read           # «Saṅghādisesakaṇḍa», a title of the collection
