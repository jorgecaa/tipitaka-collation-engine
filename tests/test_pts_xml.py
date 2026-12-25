"""The PTS stripped, in XML, with its corrupt stretches marked, and collated from there
(`pts_strip`, `pts_xml`, `pts_corruption`)."""
import re
import xml.etree.ElementTree as ET

import pytest

from foureditions.sources import gretil, pts, pts_clean, pts_corruption, pts_strip, pts_xml

RULE = '-' * 74
HTML = f'''<b>[page 008]</b><BR>
<i>8                   Pārāyanavagga.</i><BR>
evaṃ<span class="red">1</span> me sutaṃ<span class="red"><sup>2</sup></span> <span class="red">yo</span> ca*<BR>
<i>9   Pārāyanavagga.</i><BR>
<i>Paṭhamo vaggo</i><BR>
<span class="red"><BR>
{RULE}<BR>
     1 Bp evam.<BR>
</span><BR>
'''


# --- 1. what is taken out --------------------------------------------------------------------

def test_se_quitan_notas_aparato_y_cabecera_y_queda_el_texto():
    p = gretil.part(pts_strip.canonical(HTML), mark_calls=True)[8]
    body = pts_strip.heads_inside(p.texto)[0]
    assert 'Bp evam' in p.aparato and 'Bp' not in body and RULE not in body
    assert 'Pārāyanavagga' in p.encabezado
    assert 'yo' in body and 'Paṭhamo vaggo' in body             # red text and italics that are text


@pytest.mark.parametrize('red,call', [
    ('<span class="red">1</span>', True), ('<span class="red">*</span>', True),
    ('<REDLINE><SUP>3</SUP></REDLINE>', True), ('<span class="red">&1</span>', True),
    ('<span class="red">yo</span>', False), ('<span class="red">1 yo</span>', False)])
def test_en_rojo_un_numero_es_llamada_y_una_palabra_es_texto(red, call):
    assert ('<sup>' in pts_strip.canonical(f'a{red}b')) is call


def test_los_signos_de_nota_salen_y_se_dicen():
    s = pts_strip.strip('*ye vajanti* {cross}kathañ ca siyā:{cross} evaṃ12 me\n' + RULE + '\nsutaṃ', 'Sn')
    assert s.text == 'ye vajanti kathañ ca siyā: evaṃ me\n\nsutaṃ'
    assert ('raya', RULE) in s.removed and ('llamada', '12') in s.removed


def test_los_rotulos_de_gretil_salen():
    s = pts_strip.strip('gātham āha: Ja_I:1 Apaṇṇakaṃ ṭhānam eke', 'Ja I')
    assert s.text.split() == 'gātham āha: Apaṇṇakaṃ ṭhānam eke'.split() and s.removed[0][0] == 'rótulo de GRETIL'
    assert pts_strip.strip('te dasa.  // Dhp_*1 //', 'Dhp').text == 'te dasa.  //  //'
    assert 'Ja_' not in pts.page('Ja I', 104).text and 'Dhp_' not in pts.page('Dhp', 119).text


def test_la_cruz_de_trenckner_no_es_una_llamada():
    assert pts_strip.strip('evarūpaṃ {cross}vabbhācitam', 'MN I').text == 'evarūpaṃ †vabbhācitam'


def test_el_asterisco_dentro_de_palabra_la_deja_entera_y_entre_dos_palabras_las_separa():
    assert pts_strip.strip('jhāna*ratā dhīrā*parivārenti *guttadvāre*susaṃvuto sahassā*ni*imā yasa*ppattā', 'Ap').text \
        == 'jhānaratā dhīrā parivārenti guttadvāre susaṃvuto sahassāni imā yasappattā'


def test_cada_par_de_la_lista_esta_una_vez_en_el_apadana():
    """The list is of places of the printed book: a pair that no longer fits one is a mistake of the list."""
    found = []
    for n in gretil.numbers('Ap'):
        text = gretil.clean_page('Ap', n)[0].texto
        for m in pts_strip._SIGNED.finditer(text):
            if pts_strip._two_words(m) != m.group(0):
                found.append(n)
    assert found == [26, 38, 45, 46, 137, 241, 274, 345, 514, 526, 569, 596, 598]
    assert len(found) == len(pts_strip._TWO_WORDS)


@pytest.mark.parametrize('text', ['', 'evaṃ me sutaṃ -- ekaṃ samayaṃ',
                                  '1. Paṭhamo vaggo\n     12. Dutiyo', '{evaṃ} [pe] (2) -- pe --', 'a < b & c > d'])
def test_lo_que_es_texto_no_se_toca(text):
    assert pts_strip.strip(text, 'DN I') == (text, ())


# --- 2. XML ----------------------------------------------------------------------------------

@pytest.mark.parametrize('text', [
    '', '\n', 'a < b & c > d "e" \'f\' ]]>', '  sangati,\n\n     ti gātho ca . . . pe . . . ti',
    '{evaṃ} me † sutaṃ', 'tab\tretorno\rfin'])
def test_el_texto_vuelve_letra_por_letra(text):
    assert pts_xml.read(pts_xml.page_xml(text, 'DN I', 1)).text == text


def test_la_pagina_dice_numero_volumen_y_edicion():
    root = ET.fromstring(pts_xml.page_xml('evaṃ', 'MN I', 172))
    assert root.tag == 'page' and root.attrib == {'n': '172', 'vol': 'I', 'edition': 'P'}
    assert 'vol' not in ET.fromstring(pts_xml.page_xml('evaṃ', 'Dhp', 1)).attrib


def test_lineas_abreviaturas_folios_y_voz_del_editor():
    xml = pts_xml.page_xml('evaṃ . . . pe . . . sutaṃ\n\n[F._14] me (repeat from p. 85) ca\n'
                           '[As in the preceding Sutta]', 'SN IV', 47)
    root = ET.fromstring(xml)
    assert [e.get('n') for e in root.iter('lb')] == ['1', '2', '3']
    assert [e.text for e in root.iter('pe')] == ['. . . pe . . .']
    assert [e.get('n') for e in root.iter('folio')] == ['14']
    r = pts_xml.read(xml)
    assert 'repeat' not in r.text and 'preceding' not in r.text and 'F. 14' not in r.text
    assert len(r.editorial) == 2 and r.text.endswith(pts_xml.REFERENCE_MARK)


def test_el_caracter_que_xml_no_escribe_no_rompe_el_documento():
    xml = pts_xml.page_xml('evaṃ\x07 me', 'DN I', 1)
    assert ET.fromstring(xml).find('corruption').attrib == {'type': 'control-character', 'code': '0007'}


def test_el_documento_entero_es_xml_y_lleva_sus_paginas():
    root = ET.fromstring(pts.xml('MN I', 171, 173).encode())
    assert root.tag == 'TEI.2' and [p.get('n') for p in root.iter('page')] == ['171', '172', '173']


# --- 3. corruption ---------------------------------------------------------------------------

@pytest.mark.parametrize('volume,text,kind,what', [
    ('MN I', 'evarūpaṃ †vabbhācitam iti', 'crux', '†vabbhācitam'),
    ('Vin II', 'attḥÅānaṃ', 'foreign-character', 'attḥÅānaṃ'),
    ('Ja VI', 'Guldtxrning', 'foreign-letter', 'Guldtxrning'),
    ('Dukap', 'ca 4cakkhāya', 'digit-in-word', '4cakkhāya'),
    ('Ap', 'NagareBandhumatiyā', 'joined-words', 'NagareBandhumatiyā'),
    ('SN II', 'nāṃarūpaṃ', 'impossible-niggahita', 'nāṃarūpaṃ')])
def test_cada_clase_de_corrupcion(volume, text, kind, what):
    (s,) = pts_corruption.segments(text, volume)
    assert (s.kind, text[s.start:s.end]) == (kind, what)
    (el,) = ET.fromstring(pts_xml.page_xml(text, volume, 1)).iter('corruption')
    assert el.get('type') == kind and ''.join(el.itertext()) == what


@pytest.mark.parametrize('volume,text', [
    ('DN I', ''), ('DN I', 'Evaṃ me sutaṃ. Ekaṃ samayaṃ Bhagavā'), ('Sn', 'nâgacchanti ccxxiii X'),
    ('Yam I', 'rūpadhº uppajjati'), ('Pp', '10b. idh’ ekacco'), ('DN III', 'MahāPurisassa'),
    ('MN I', 'kiṃanusayo evaṃadhippāyā'), ('Kv', 'reading saṅkhārā for rūpaṃ'), ('Ap', 'SĪHĀSANIYAVAGGO')])
def test_lo_que_parece_corrupto_y_no_lo_es(volume, text):
    assert pts_corruption.segments(text, volume) == []


def test_la_marca_escapa_su_contenido():
    xml = pts_xml.page_xml('a & †b<c', 'MN I', 1)
    assert '&amp;' in xml and '&lt;' in xml and pts_xml.read(xml).text == 'a & †b<c'


# --- 4. the collation ------------------------------------------------------------------------

def test_la_pagina_del_cotejo_sale_de_su_xml():
    p = pts.page('MN I', 172)
    assert '†vabbhācitam' in pts.page_xml('MN I', 172)
    (c,) = p.corruption
    assert c == ('crux', '†vabbhācitam-etan-ti', 31)
    assert 'vabbhācitam' in p.text                              # it is marked, not taken out


def test_la_ultima_pagina_del_parivara_acaba_en_su_texto():
    """Vin V 226: its four notes were read as text (blanks before the rule)."""
    p = pts.page('Vin V', 226)
    assert p.text.rstrip().endswith('sobhatīti. |') and 'maggaññu' in p.apparatus


def test_la_pagina_9_del_apadana_existe():
    assert pts.page('Ap', 9).text and 'page' not in pts.page('Ap', 8).text


def test_lo_guardado_es_lo_que_da_el_codigo():
    for v, n in (('Ap', 26), ('Vin III', 9), ('Nidd II', 37), ('MN I', 172)):
        assert pts_clean.page(v, n).texto == pts_strip.strip(gretil.clean_page(v, n)[0].texto, v).text


def test_el_cotejo_recibe_el_texto_del_xml_y_anota_lo_corrupto():
    """MN 26 takes in MN I 172: its text enters with the marked word, and the report says where it is."""
    from foureditions.alignment import collate
    units, report = collate._units(), {}
    got = collate.texts(units, collate.locate(units, 'MN 26'), report)
    assert 'vabbhācitam' in got['pts'] and '<' not in got['pts']
    assert ['MN I 172', 31, 'crux', '†vabbhācitam-etan-ti'] in report['pts: segmentos corruptos']


def test_todas_las_abreviaturas_de_feer_siguen_en_su_columna():
    """The table places each `°` by line and column of the page as `pts.page` gives it."""
    from foureditions.alignment import collate
    lost = {}
    for ref in collate._feer_groups():
        volume, n = ref.rsplit(' ', 1)
        report = {}
        collate._feer_expanded(ref, pts.page(volume, int(n)).text, report)
        k = report.get('pts: abreviaturas de Feer no halladas en la página')
        if k:
            lost[ref] = k
    assert lost == {}
