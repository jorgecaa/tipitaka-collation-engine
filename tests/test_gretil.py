"""PTS read from GRETIL (`gretil.py`, `PLAN-gretil.md` phase 1)."""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import os

import pytest

import gretil

PAGE = '''<b>[page 008]</b><BR>
<i>8                   BRAHMAJĀLA SUTTA.            [D. i. 1. 17</i><BR>
[purisa-kathaṃ] sūra-kathaṃ {kumbhaṭṭhā-<BR>
na}-kathaṃ -- Aviciṇṇan<span class="red"><sup>1</sup></span> te viparāvattaṃ --<BR>
yāvañ c'; idaṃ tena &#8216;etaṃ santan'; ti passato; evan'; ti. ||<BR>
<BR>
<span class="red">--------------------------------------------------------------------------<BR>
     1 Bp uppilāvit- throughout.<BR>
</span><BR>
<b>[page 009]</b><BR>
<i>D. i. 1. 21]             MAHĀ-SĪLA.                        9</i><BR>
<b>SN_1.1,4.6. Saddhā.</b><BR>
bhāveti viveka- virāga- nirodha-<BR>
nissitaṃ || Khīṇā jāti- -nāparam viveka-<BR>
[pe] la ||<BR>
- Phasso tissa vacanīyaṃ kalyā-<BR>
ṇamittatā<BR>
'''


def test_la_pagina_sale_partida_en_encabezado_cuerpo_y_notas():
    p = gretil.part(PAGE)[8]
    assert p.encabezado.startswith('8') and 'BRAHMAJĀLA SUTTA.' in p.encabezado
    assert p.aparato == '     1 Bp uppilāvit- throughout.'
    assert 'BRAHMAJĀLA' not in p.texto and 'uppilāvit' not in p.texto


def test_la_llamada_va_pegada_a_la_palabra_y_las_llaves_se_quedan():
    t = gretil.part(PAGE)[8].texto
    assert 'Aviciṇṇan1 te' in t and '{kumbhaṭṭhā-\nna}-kathaṃ' in t and t.rstrip().endswith('║')


def test_el_apostrofo_es_elision_ante_vocal_y_comilla_si_no():
    t = gretil.part(PAGE)[8].texto
    assert "yāvañ c' idaṃ" in t             # consonant + vowel: elision
    assert '‘etaṃ santan’ ti passato' in t   # after consonant but before `ti`: closing mark
    assert 'evan’ ti.' in t


def test_el_signo_de_abreviacion_se_recupera_donde_el_guion_no_es_de_composicion():
    t = gretil.part(PAGE)[9].texto
    assert t.startswith('Saddhā.')                       # without GRETIL marker
    assert 'vivekaº virāgaº nirodha-\nnissitaṃ' in t     # retain line-break marker
    assert 'jātiº ºnāparam' in t and 'vivekaº\n[pe] la' in t
    assert 'º Phasso' in t
    assert 'kalyā-\nṇamittatā' in t                      # word break: hyphen


def test_los_dieciseis_volumenes_estan_y_se_leen():
    if not os.path.isdir(gretil.FOLDER):
        pytest.skip('los archivos de GRETIL no están en esta máquina')
    # sixteen four-nikāya volumes plus Sutta Nipāta (Jorge, 2026-10-16)
    # Theragāthā and Therīgāthā, one PTS volume in two files
    # (2026-10-23: eighteen further Khuddaka volumes for review; none collated)
    assert len(gretil.FILES) == 54 and 'Kv' in gretil.FILES and 'Vin V' in gretil.FILES and 'Mil' in gretil.FILES and 'Ud' in gretil.FILES and 'Ja VI' in gretil.FILES
    assert 'Sn' in gretil.FILES and 'Dhp' in gretil.FILES and 'Th & Th' in gretil.FILES
    assert len(gretil.rutas('Th & Th')) == 2 and 'THERĪ-GĀTHĀ' in gretil.page('Th & Th', 123).texto
    assert 'Uragasutta' in gretil.page('Sn', 1).texto
    assert 'Yamakavagga' in gretil.page('Dhp', 1).texto
    assert 'Dhp_' not in gretil.page('Dhp', 1).texto
    assert len(gretil.numbers('Dhp')) == 120
    for volume, first in (('DN I', 1), ('MN I', 1), ('SN V', 478), ('AN IV', 466)):
        assert gretil.page(volume, first).texto.strip()
    assert 'Evam me sutaṃ' in gretil.page('DN I', 1).texto
    assert 'anubaddhā1 honti' in gretil.page('DN I', 1).texto
    assert 112 not in gretil.paginas('SN II')            # file is damaged here
    # two actual pages with damaged markers
    assert gretil.page('DN II', 282).texto.startswith('sevitabbaṃ')
    assert 'Evaṃ me sutam' in gretil.page('SN II', 129).texto


def test_una_hoja_revisada_se_parte_en_titulillo_cuerpo_y_notas():
    sheet = """XII. 67. 22]
MAHĀVAGGO SATTAMO
113
sayaṃkatañca jarāmaraṇaṃ¹ udāhu paraṁkataṃ
ṇanti||||
7–18 Kimnu kho bhavo|| pe||||² sayaṃkatam
68 (8) Kosambi||
¹ S¹-³ omits naparaṃ
² Complete in S¹-³
9
Digitized by Google"""
    p = gretil.of_sheet(113, sheet)
    assert p.encabezado == 'XII. 67. 22] MAHĀVAGGO SATTAMO 113'
    assert p.texto.split('\n') == ['sayaṃkatañca jarāmaraṇaṃ1 udāhu paraṃkataṃ', 'ṇanti║ ║',
                                   '7–18 Kimnu kho bhavo║ pe║ ║2 sayaṃkatam',
                                   '68 (8) Kosambi║']
    assert p.aparato == '1 S1-3 omits naparaṃ\n2 Complete in S1-3'


def test_las_paginas_rotas_de_gretil_valen_cuando_estan_revisadas():
    if not os.path.isdir(gretil.FOLDER) or not gretil.reviewed():
        pytest.skip('sin los archivos de GRETIL o sin páginas revisadas')
    for n in range(109, 117):
        p = gretil.page('SN II', n)
        assert p is not None and '║' in p.texto and '||' not in p.texto
    assert 110 in gretil.numbers('SN II')


def test_el_guion_tras_apostrofo_o_parentesis_no_es_abreviacion():
    chunk = "Sir'; -avhāyanaṃ iti<BR>\nAccaya (-akodhano).<BR>\nla [-pe] ||<BR>\njāti- -nāparam<BR>\n"
    t = gretil.cuerpo(chunk)
    assert "Sir' -avhāyanaṃ" in t and '(-akodhano)' in t and '[-pe]' in t
    assert 'jātiº ºnāparam' in t


def test_todas_las_correcciones_encajan_en_lo_que_gretil_trae():
    """Approved or not, every correction must concern GRETIL text on that
    page with the stated occurrence count. Changes to GRETIL or its reader
    must be detected.

    Check sequentially as `corregida` applies corrections: later entries may
    concern earlier output (Jackson, 2026-11-02, after Jorge restored Feer)."""
    import json
    if not os.path.isdir(gretil.FOLDER) or not os.path.exists(gretil.CORRECTIONS):
        pytest.skip('sin los archivos de GRETIL o sin correcciones')
    with open(gretil.CORRECTIONS, encoding='utf-8') as fh:
        todas = json.load(fh)['correcciones']
    assert todas
    texts = {}
    for c in todas:
        part = c.get('parte', 'texto')                  # the body, or the notes (`aparato`)
        k = (c['volumen'], c['pagina'], part)
        t = texts.get(k) or getattr(gretil.paginas(c['volumen'])[c['pagina']], part)
        assert t.count(c['de']) == c.get('veces', 1), (c['volumen'], c['pagina'], part, c['de'])
        if c.get('aprobada'):
            texts[k] = t.replace(c['de'], c['a'])


def test_la_pagina_sale_con_sus_correcciones_aprobadas():
    if not os.path.isdir(gretil.FOLDER) or ('MN I', 38) not in gretil.corrections():
        pytest.skip('sin los archivos de GRETIL o sin esa corrección aprobada')
    assert 'khīnā jāti' in gretil.paginas('MN I')[38].texto      # GRETIL text
    assert 'khīṇā jāti' in gretil.page('MN I', 38).texto       # printed text


def test_las_correcciones_aprobadas_no_exigen_escaneo(monkeypatch):
    """This project ships without scans: every approved correction applies,
    not only the DOP ones (Four Editions requires a scan for the others)."""
    if not os.path.isdir(gretil.FOLDER):
        pytest.skip('los archivos de GRETIL no están en esta máquina')
    import json
    from foureditions.review import scan_policy
    expected = {}
    for path in (gretil.CORRECTIONS, gretil.CHARACTER_LAYER):
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                for c in json.load(fh)['correcciones']:
                    if c.get('aprobada') and c.get('parte', 'texto') == 'texto':
                        expected.setdefault((c['volumen'], c['pagina']), []).append(c)
    monkeypatch.setattr(scan_policy, 'pts_page', lambda volume, pagina: False)
    gretil.corrections.cache_clear()
    try:
        assert gretil.corrections() == expected
    finally:
        gretil.corrections.cache_clear()
    origins = [c['origen'] for cs in expected.values() for c in cs]
    assert any(not o.startswith('DOP') for o in origins)


def test_el_samyutta_entrega_el_signo_de_abreviacion_como_grado():
    """SN displays omission sign `°`; other volumes retain `º`.

    GRETIL uses neither: `cuerpo` converts a hyphen to `º`. Substitute in
    the page returned by `gretil.page`, not files (Jorge, 2026-10-21)."""
    if not os.path.isdir(gretil.FOLDER):
        pytest.skip('los archivos de GRETIL no están en esta máquina')
    for volume in ('SN I', 'SN II', 'SN III', 'SN IV', 'SN V'):
        for p in gretil.paginas(volume).values():
            if 'º' not in p.texto:
                continue
            q = gretil.page(volume, p.numero)
            assert q is not None
            assert 'º' not in q.texto, (volume, p.numero)
            assert '°' in q.texto, (volume, p.numero)
    mn = next(p for p in gretil.paginas('MN I').values() if 'º' in p.texto)
    assert 'º' in gretil.page('MN I', mn.numero).texto


# ───────────── PLAN-caracteres-gretil.md phase 2: monitor input
def test_gretil_exige_nfc_y_lo_dice():
    """A decomposed letter (`a` + macron) would silently split during
    collation; report an error rather than silently converting it."""
    import pytest
    decomposed = 'samādhi'
    with pytest.raises(ValueError, match='NFC'):
        gretil._require_nfc(decomposed, 'prueba')
    assert gretil._require_nfc('samādhi', 'prueba') == 'samādhi'
    with pytest.raises(ValueError, match='NFC'):
        gretil.of_sheet(1, 'MN I\n' + decomposed + '\n')


def test_gretil_no_entrega_fines_de_linea_de_windows():
    """GRETIL files use CRLF; patterns expect `\\n`."""
    for volume in ('DN I', 'Sn', 'Th & Th'):
        for pg in gretil.paginas(volume).values():
            assert '\r' not in pg.texto + pg.aparato + pg.encabezado, (volume, pg.numero)


#: Non-Pāli, non-whitespace characters returned by `pts.text()` across four
#: nikāyas and Sutta Nipāta (measured 2026-10-22). New characters introduced
#: by GRETIL, OCR or reviewed sheets must fail this test and be named.
#: `ṣ` is GRETIL's own: it stands in the erratum it keeps in braces on MN III 81
#: (`bhikkhūsaṃgheṣanti`), which the layer must not touch (Jorge, 2026-11-16).
ALLOWED_CHARACTERS = set('!"&\'()*,-.0123456789:;<>?X[]^fx|°ḥ†…ṣ')


def _disallowed(text):
    pali = set('aāiīuūeokgṅcjñṭḍṇtdnpbmyrlvshḷṃ')
    return {c for c in text
            if c.lower() not in pali and not c.isspace() and c not in ALLOWED_CHARACTERS}


def test_la_vigilancia_de_caracteres_puede_fallar():
    """Control: detect a character outside the allowed list."""
    assert _disallowed('evaṃ me sutaṃ.') == set()
    assert _disallowed('evaṃ ß me\u0304') == {'ß', '\u0304'}


@pytest.mark.lento
def test_el_texto_de_la_pts_no_trae_caracteres_nuevos():
    import pts
    nuevos = {}
    for volume in gretil.FILES:
        if not (volume[:2] in ('DN', 'MN', 'SN', 'AN') or volume == 'Sn'):
            continue
        for c in _disallowed(pts.text(volume)):
            nuevos.setdefault(c, []).append(volume)
    assert not nuevos, {f'U+{ord(c):04X} {c!r}': v for c, v in nuevos.items()}


def test_gretil_quita_los_caracteres_de_control_que_no_son_texto():
    assert gretil.cuerpo('he ca\x07 [F._28]  156.\n\tKacci') == 'he ca [F._28]  156.\n\tKacci'
    assert '\x07' not in gretil.page('Sn', next(
        n for n, p in gretil.paginas('Sn').items() if '[F._28]' in p.texto)).texto


def test_la_capa_de_caracteres_encaja_y_se_levanta():
    """`revision-pts/capa-caracteres.json` (PLAN-caracteres-gretil.md phase 5):
    each entry matches GRETIL input; corrected pages lose removed signs,
    while `raw` retains them. A layer is useful because it can be removed."""
    import json
    import pts
    with open(gretil.CHARACTER_LAYER, encoding='utf-8') as fh:
        entries = json.load(fh)['correcciones']
    assert entries and all(e['origen'] for e in entries)
    entries = [e for e in entries if e['aprobada']]       # corrections withdrawn by Jorge no longer apply
    for e in entries:
        part = e.get('parte', 'texto')                         # the body, or the footnotes
        raw = getattr(gretil.paginas(e['volumen'])[e['pagina']], part)
        assert raw.count(e['de']) >= e['veces'], e          # matches; otherwise corregida() raises
        pg = gretil.page(e['volumen'], e['pagina'])           # applies without error
        assert e['de'] not in getattr(pg, part) or e['de'] in e['a'], e
    for v, n in {(e['volumen'], e['pagina']) for e in entries if e['volumen'] == 'MN I'}:
        assert '^' not in gretil.page(v, n).texto, (v, n)
    assert '^' in pts.page('MN I', 136, raw=True).text        # `raw` removes the layer
    assert '^' not in pts.page('MN I', 136).text


def test_la_capa_de_caracteres_no_toca_lo_que_no_dice():
    """Unlisted AN I pages retain `<…>`: the layer corrects verified cases,
    not patterns."""
    assert '<' in gretil.page('AN I', 249).texto
