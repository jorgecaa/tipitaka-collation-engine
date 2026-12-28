"""Tests of decisions made by `collated.py` when writing XML."""
from pathlib import Path as _WorkspacePath
from foureditions.config.runtime import workspace_root, project_path, module_file, code_files
import os

import pytest

col = pytest.importorskip('colacionada')
pytest.importorskip('rapidfuzz')


@pytest.mark.parametrize('titulo, lectura', [
    ('vatthasuttaṃ', 'vatthūpamasuttaṃ'),      # a different name
    ('goliyānisuttaṃ', 'golissānisuttaṃ'),
    ('gaggarāsuttaṃ', 'gaggarā'),              # PTS title omits -suttaṃ
    ('dutiyasiṅgālasuttaṃ', 'siṅgālaka'),      # and preceding ordinal
    ('paṭhamo', 'pathamo'),                    # two ordinals
    ('navamo', 'catuttho'),                    # different vagga count
])
def test_un_titulo_contra_otro_titulo(titulo, lectura):
    """Include with a flag: the witness titles the same location differently."""
    assert col.title_against_title(titulo, lectura)


@pytest.mark.parametrize('titulo, lectura', [
    ('gaṇakamoggallānasuttaṃ', 'evaṃ'),        # first sutta word
    ('jarāvaggo', 'sāvatthiyaṃ'),
    ('mātuposakasuttaṃ', 'sāvatthiyaṃ'),
    ('maghadevasuttaṃ', 'evam'),               # exclude uncertain case
    ('yaññakathā', ''),                        # omission is not a different title
    ('paṭipattivaggo', 'paṭipattivaggo sabbam eva'),   # neither is addition
])
def test_un_titulo_contra_el_cuerpo_no_lo_es(titulo, lectura):
    """Exclude: witness has no title here; collation paired the VRI title
    with the first available text (`informe.md`, §27)."""
    assert not col.title_against_title(titulo, lectura)


def test_el_parrafo_de_titulo_se_reconoce_por_su_clase():
    raw = ('<p rend="bodytext">evaṃ me sutaṃ</p>\n'
           '<p rend="subhead">Yaññakathā</p>\n'
           '<p rend="bodytext">yathārūpe <pb ed="P" n="2.1" /> kho rājañña</p>')
    assert not col._in_title(raw, raw.index('sutaṃ'))
    assert col._in_title(raw, raw.index('Yaññakathā') + 5)
    # intraparagraph page marks do not interfere
    assert not col._in_title(raw, raw.index('rājañña'))


def test_la_pareja_cruzada_se_reconoce_por_el_parecido():
    """`pana mayaṃ`: "Eᵉ mayam" attached to `pana`, "Eᵉ absent" at `mayaṃ`."""
    import foureditions.apparatus.collated as c
    assert c.crossed('mayam', 'pana', 'mayaṃ')
    assert c.crossed('neva', 'na', 'ceva')
    # a reading matching its own lemma is not crossed, even beside an omission
    assert not c.crossed('kho', 'ca', 'bhikkhave')
    assert not c.crossed('sañjayena', 'sañcayena', 'belaṭṭhaputtena')
    # retain if equally or more similar to its own lemma
    assert not c.crossed('gacchati', 'gacchanti', 'gacchantī')
    assert not c.crossed('', 'pana', 'mayaṃ')


def test_el_ordinal_que_cierra_el_sutta_se_reconoce_por_el_sitio():
    """`…vussatī’’ti. navamaṃ;</p>` closes a sutta; `dutiyaṃ jhānaṃ` is text."""
    import foureditions.apparatus.collated as c
    raw = 'vussatī’’ti. navamaṃ;</p>\r\n<p rend="bodytext">x'
    assert c.closing_ordinal(raw, raw.index('navamaṃ') + len('navamaṃ'), 'navamaṃ')
    raw = 'pītisukhaṃ dutiyaṃ jhānaṃ upasampajja viharati.</p>'
    assert not c.closing_ordinal(raw, raw.index('dutiyaṃ') + len('dutiyaṃ'), 'dutiyaṃ')
    # with a page mark between ordinal and paragraph end
    raw = 'ti. Dutiyaṃ. <pb ed="V" n="2.0031" /></p>'
    assert c.closing_ordinal(raw, raw.index('Dutiyaṃ') + len('Dutiyaṃ'), 'dutiyaṃ')
    # a nonordinal word does not qualify even at paragraph end
    raw = 'abhinandunti.</p>'
    assert not c.closing_ordinal(raw, len('abhinandunti'), 'abhinandunti')


def test_no_shortcut_lets_a_reading_in():
    """Jorge, 2026-12-13: «solo deja la regeneración normal + las rondas»."""
    import foureditions.apparatus.collated as c
    from foureditions.verification import verify as v
    assert not any((c.RECOVER_CHECKED, c.TWIN_READINGS, c.NIDANA_FORMS, c.PRINTED_PAGE, c.SECOND_CHANCE,
                    v.DETERMINISTIC, v.PRINTED_PAGE, v.NIDANA_ROUTE))
    assert not c.recovered('lectura', 'palabra por palabra', c.CHECKED)


def test_que_lecturas_entran_bajo_el_umbral(monkeypatch):
    import foureditions.apparatus.collated as c
    monkeypatch.setattr(c, 'RECOVER_CHECKED', True)     # off since 2026-12-13
    ok = c.CHECKED
    assert c.recovered('lectura', 'palabra por palabra', ok)
    assert c.recovered('lectura', 'nota doble (una palabra varía y otra se añade)', ok)
    # exclude poorer Jackson agreement, nonreadings
    # and claims unsupported by verification
    assert not c.recovered('lectura', 'otro número de palabras (±1)', ok)
    assert not c.recovered('omisión', 'palabra por palabra', ok)
    assert not c.recovered('lectura', 'palabra por palabra',
                            'el testigo trae lo de la base')


def test_cuando_la_base_esta_sola():
    import foureditions.apparatus.collated as c
    read = lambda x: {'lectura': x}                           # noqa: E731
    silent, abbreviation = {'silencio': 'om.'}, {'silencio': 'abbr.'}

    def note(ce, ee, se, **mas):
        return {k: v for k, v in (('Ce', ce), ('Ee', ee), ('Se', se)) if v} | mas
    assert c.base_alone(note(read('sato'), read('sato'), read('sato')))
    assert c.base_alone(note(silent, silent, silent))
    # apparatus declarations in the same note neither count nor interfere
    assert c.base_alone(note(read('sato'), read('sato'), read('sato'),
                            **{'pts-vl': read('sati')}))
    # reject differing readings, missing witnesses, or mixed silence/text
    assert not c.base_alone(note(read('sato'), read('sato'), read('sati')))
    assert not c.base_alone(note(read('sato'), read('sato'), None))
    assert not c.base_alone(note(read('sato'), silent, read('sato')))
    # three abbreviating witnesses do not constitute a reading
    assert not c.base_alone(note(abbreviation, abbreviation, abbreviation))


def test_las_subvariantes_estan_apagadas_y_se_encienden_con_el_interruptor(monkeypatch):
    """PTS/BJT apparatus declarations enter XML only if requested.
    **Nor does VRI as our own note** (Jorge, 2026-10-28): retain its original
    `<note>`; `Bᵉ ᵛ·ˡ·` duplicated it (formerly always included since 2026-10-15)."""
    import foureditions.apparatus.collated as c
    assert c.SUBVARIANTS is False and c.VRI_VL is False
    for key in ('pts-vl', 'bjt-vl2', 'vri-vl', 'vri-vl2'):
        assert c._of_the_vri(key)
    monkeypatch.setattr(c, 'VRI_VL', True)
    assert not c._of_the_vri('vri-vl') and not c._of_the_vri('vri-vl2')
    for key in ('pts', 'se', 'bjt'):
        assert not c._of_the_vri(key)
    monkeypatch.setattr(c, 'SUBVARIANTS', True)
    assert not c._of_the_vri('pts-vl') and not c._of_the_vri('vri-vl')


def test_las_paginas_de_revision_no_entran_en_la_huella(monkeypatch):
    """Review pages (`revisa_*.py`) are outside XML generation's dependency
    chain (PLAN-revision-web.md phase 0; Jorge, 2026-10-22: "remove them").
    Fixing review persistence must not force recollation. Inspect hashed
    file membership, not hashes; `collate.py` is the positive control."""
    seen = []
    monkeypatch.setattr(col, '_fingerprint_of', lambda routes, content=True: seen.extend(routes) or '')
    col.entries_fingerprint([])
    col.collation_fingerprint([])
    names = {os.path.basename(r) for r in seen}
    assert 'collate.py' in names
    assert not {n for n in names if n.startswith('revisa_')}


def test_el_progreso_no_entra_en_la_huella(monkeypatch):
    """Console `--progress` changes neither generated output nor regeneration requirements."""
    import foureditions.apparatus.collated as c
    monkeypatch.setattr(c, '_fingerprint_of', lambda *a, **k: 'x')
    assert c.entries_fingerprint(['--all']) == c.entries_fingerprint(['--all', '--progress'])


def test_el_progreso_solo_habla_si_se_pide(capsys, monkeypatch):
    import foureditions.apparatus.collated as c
    monkeypatch.setattr(c, 'PROGRESS', False)
    c._progress('no se ve')
    assert capsys.readouterr().err == ''
    monkeypatch.setattr(c, 'PROGRESS', True)
    c._progress('se ve')
    assert 'se ve' in capsys.readouterr().err


def test_la_huella_regenera_se_detiene_y_se_puede_sellar(tmp_path, monkeypatch):
    """Without prior fingerprint, regenerate; unchanged, stop before `_main`;
    `--force` always regenerates; `--seal` records the current fingerprint
    WITHOUT regeneration and states changes (Jorge, 2026-10-15)."""
    import io
    import os
    import contextlib
    import json
    import foureditions.apparatus.collated as c
    monkeypatch.setattr(c, 'FINGERPRINT', str(tmp_path / 'HUELLA.json'))
    # otherwise `main` cleans the REAL `.cache-cotejo/`, deleting directories
    # outside the current fingerprint (lost XML records on 2026-10-24)
    monkeypatch.setenv('COLACIONADA_SIN_CACHE', '1')
    from foureditions.cli import build_cython
    monkeypatch.setattr(build_cython, 'not_compiled', lambda: [])
    calls = []
    monkeypatch.setattr(c, '_main', lambda argv: (calls.append(list(argv)) or 0))

    def corre(argv):
        with contextlib.redirect_stderr(io.StringIO()) as e:
            r = c.main(argv)
        return r, e.getvalue()
    corre(['--all'])
    assert len(calls) == 1 and os.path.exists(c.FINGERPRINT)           # no prior fingerprint: regenerate
    corre(['--all'])
    assert len(calls) == 1                                        # unchanged: stop
    corre(['--all', '--force'])
    assert len(calls) == 2                                        # forced: regenerate
    hecha = json.load(open(c.FINGERPRINT))
    hecha['partes']['PTS (GRETIL)'] = 'otra'                         # changed since then
    json.dump(hecha, open(c.FINGERPRINT, 'w'))
    r, msg = corre(['--all', '--seal'])
    assert len(calls) == 2 and r == 0                             # sealing does not regenerate
    stamp = json.load(open(c.FINGERPRINT))
    assert stamp['sellada_sin_regenerar']['cambiaba'] == ['PTS (GRETIL)'] and 'PTS (GRETIL)' in msg
    corre(['--all'])
    assert len(calls) == 2                                        # already sealed: stop


def test_lo_que_no_se_puede_cotejar_no_se_reintenta_entre_vueltas(tmp_path, monkeypatch):
    """Jorge, 2026-11-01: "do not recollate unchanged material between rounds".
    Cache anchorless-span refusal (`collate.TooBigBlock`) like successful
    collation; the second round reuses it without retrying."""
    import collate
    import tex
    import foureditions.apparatus.collated as c
    monkeypatch.setenv('COLACIONADA_CACHE', str(tmp_path))
    times = []

    def coteja(argv):
        times.append(argv)
        raise collate.TooBigBlock('un tramo de 44211 palabras sin anclas')
    monkeypatch.setattr(tex, 'main', coteja)
    for _ in range(2):
        with pytest.raises(collate.TooBigBlock, match='44211'):
            c.aparato('Yam I.7')
    assert len(times) == 1
    # other failures (memory, machine) are retried
    monkeypatch.setattr(tex, 'main', lambda argv: (times.append(argv), 1 / 0))
    for _ in range(2):
        with pytest.raises(ZeroDivisionError):
            c.aparato('Yam I.5')
    assert len(times) == 3


@pytest.mark.parametrize('lectura, pts, una', [
    ('sassatasaman ti', True, 'sassatasamanti'),   # PTS nasal with separate particle
    ('tadūpiyan ca', True, 'tadūpiyañca'),
    ('idaṃ', True, 'idaṃ'),
    ('sassatasaman ti', False, ''),                # PTS notation only
    ('kho ahan', True, ''),                        # two actual words
])
def test_una_palabra_une_la_nasal_de_la_pts_con_su_particula(lectura, pts, una):
    assert col.a_word(lectura, pts) == una


def test_el_lema_solo_se_marca_si_cabe_sin_romper_el_xml():
    raw = 'a <hi rend="bold">b c</hi> d e f'
    assert col._balanced('b <note>x</note> c') and not col._balanced('b</hi> d')
    d, e, f, c = (raw.index(x) + 1 for x in (' d', ' e', ' f', ' c'))
    lemmas = [{'i': 0, 'ini': d, 'fin': e + 1},     # d e
             {'i': 1, 'ini': e, 'fin': f + 1},     # e f: partial overlap with "d e"
             {'i': 2, 'ini': e, 'fin': e + 1},     # e: inside "d e"
             {'i': 3, 'ini': c, 'fin': d + 1}]     # c … d: crosses </hi>
    assert [x['i'] for x in col._lemmas_that_fit(lemmas, raw)] == [0, 2]


def test_el_lema_marcado_se_lee_como_lo_escribia_la_nota():
    import foureditions.apparatus.xml_notes as notas_xml
    raw = ('<p><seg type="collation" n="2">pathaviṃ <note>x (sī.)</note> pathavito</seg>'
           '<note type="collation" n="2" q="0.9">Cᵉ paṭhaviṃ paṭhavito</note> '
           '<seg type="collation" n="3">maññati</seg><note type="collation" n="3">Sᵉ maññatī</note></p>')
    lemmas = notas_xml.written_lemmas(raw)
    assert list(lemmas.values()) == ['pathaviṃ pathavito] ']      # single word: nothing
    assert raw[next(iter(lemmas)):].startswith('<note type="collation" n="2"')


def test_la_cadena_del_xml_no_pasa_por_ninguna_ia():
    """Jorge, 2026-10-15: deterministic end to end, no AI processing of data.
    No `tipitaka-collated/` generation module imports AI review, DeepSeek
    location, Mistral OCR or a language-model client."""
    import os
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    chain = ('colacionada', 'verifica', 'notas_xml', 'collate', 'tex', 'pts', 'gretil',
              'pali_norm', 'vri', 'se', 'bjt', 'colmena', 'expansion', 'testimonio',
              'revision', 'peyyala', 'indice', 'siglas', 'corrupcion', 'cython_alineador')
    import ast
    prohibited = {'revision_ia', 'senala', 'ocr_pts', 'ocr_auto', 'openai',
                  'mistralai', 'anthropic'}
    malos = []
    for m in chain:
        tree = ast.parse(open(module_file(m), encoding='utf-8').read())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                imports = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                imports = [node.module or ''] + [alias.name for alias in node.names]
            else:
                continue
            if any(set(name.split('.')) & prohibited for name in imports):
                malos.append(m)
    assert malos == []


def test_el_id_de_suttacentral_se_toma_de_la_unica_fila_del_mismo_parrafo(monkeypatch):
    """Keep `unit` (project/Thai index), `Be` (VRI paragraph) and `sc`
    (SuttaCentral) numbering separate. Without own `sc`, use the UNIQUE
    same-paragraph twin; two distinct candidates yield none."""
    rows = [{'id': 'SN 35.35', 'cst': {'file': 's0304m', 'paragraph': '52'}},
             {'id': 'SN 35.52', 'cst': {'file': 's0304m', 'paragraph': '52'}, 'sc': {'id': 'sn35.52'}},
             {'id': 'X 1', 'cst': {'file': 'f', 'paragraph': '1'}},
             {'id': 'X 2', 'cst': {'file': 'f', 'paragraph': '1'}, 'sc': {'id': 'x2'}},
             {'id': 'X 3', 'cst': {'file': 'f', 'paragraph': '1'}, 'sc': {'id': 'x3'}}]
    monkeypatch.setattr(col.co, '_units', lambda: rows)
    assert col.sc_by_paragraph(rows[0]) == 'sn35.52'
    assert col.sc_by_paragraph(rows[2]) == ''
    assert 'unit="SN 35.35"' in col.unit_note(rows[0], 'collated', 9) \
        and 'sc="sn35.52"' in col.unit_note(rows[0], 'collated', 9)


def test_las_claves_de_facs_se_calculan_al_generar():
    assert col.facsimile_attribute('DN', '1.30', '1.2') == {
        'Ee-facs': 'pts:DN:I:30', 'Ce-facs': 'bjt:dn-1:2'}


def test_la_nota_de_unidad_lleva_sus_claves_de_facs():
    u = {'id': 'DN 1', 'pts': {'ref': 'D i 1,7'},
         'bjt': {'file': 'dn-1', 'page': 2}}
    note = col.unit_note(u, 'collated', 1)
    assert 'Ee-facs="pts:DN:I:1"' in note
    assert 'Ce-facs="bjt:dn-1:2"' in note


def test_la_nota_de_dentro_lleva_su_lectura_entre_grados():
    """Jorge, 2026-10-16: "at the end, within the same number… °word°"."""
    assert col.with_degrees('Ms vigatacchandassa throughout', 'vigatachandassa') == \
        'Ms °vigatacchandassa° throughout'
    assert col.with_degrees('Ms absent', 'vigatachandassa') == 'Ms absent °vigatachandassa°'
    assert col.with_degrees('Ms omits', 'vigatachandassa') == 'Ms omits °vigatachandassa°'  # older XML
    assert col.with_degrees('Cᵉ Eᵉ inserts ca; Sᵉ x', 'w') == 'Cᵉ Eᵉ inserts °ca°; Sᵉ °x°'


def test_los_subsegmentos_se_leen_con_su_nota():
    import foureditions.apparatus.xml_notes as notas_xml
    raw = ('<p><seg type="collation" n="3">a <seg type="collation-sub" n="3" wit="Ms">'
           'bodhi</seg> c</seg><note type="collation" n="3">Sᵉ x; Ms °y°</note></p>')
    subs = notas_xml.subsegments(raw)
    (site, lst), = subs.items()
    assert raw[site:].startswith('<note') and lst[0][1:] == (['Ms'], ['bodhi'])
    assert raw[lst[0][0]:].startswith('</seg> c')


def test_el_lema_de_fuera_no_se_corta_en_el_subsegmento():
    """Subsegment closure differs from the outer lemma's closure (2026-10-16:
    it formerly consumed the lemma, invalidating the outer note)."""
    import foureditions.apparatus.xml_notes as notas_xml
    raw = ('<p><seg type="collation" n="3">alpha <seg type="collation-sub" n="3" wit="Ms">'
           'beta</seg> gamma</seg><note type="collation" n="3">Sᵉ x y z; Ms °y°</note></p>')
    (text,) = notas_xml.written_lemmas(raw).values()
    assert text == 'alpha … gamma] '


def test_las_siglas_del_aparato_de_la_vri_sustituyen_a_be_vl():
    """Jorge, 2026-10-16: sī. = C¹, ka. = B¹, ma. = B², kaṃ. = Kᵉ; pī./syā. separate."""
    note = {'testigos': {'vri-vl': {'lectura': 'paṇṇasaṭaṃ'}, 'Ce': {'lectura': 'paṇṇasaṭaṃ'}},
            'siglas_vri': {'vri-vl': ['C¹', 'Kᵉ']}}
    assert col.with_vri_sigla('Bᵉ ᵛ·ˡ· Cᵉ paṇṇasaṭaṃ', note) == 'Cᵉ C¹ Kᵉ paṇṇasaṭaṃ'
    # nasal: `upagaṃchi` and `upagañchi` are one reading, rendered with `ñ`
    una = {'testigos': {'vri-vl': {'lectura': 'upagañchi'}, 'Ce': {'lectura': 'upagaṃchi'}},
           'siglas_vri': {'vri-vl': ['C¹', 'Eᵉ', 'Kᵉ', 'Sᵉ']}}
    assert col.with_vri_sigla('Bᵉ ᵛ·ˡ· Cᵉ upagañchi', una) == \
        'Cᵉ C¹ Eᵉ Kᵉ Sᵉ upagañchi'
    assert col.with_vri_sigla('Sᵉ x; Bᵉ ᵛ·ˡ· paṇṇasaṭaṃ throughout', note) == \
        'Sᵉ x; C¹ Kᵉ paṇṇasaṭaṃ throughout'
    import foureditions.apparatus.xml_notes as notas_xml
    assert notas_xml.clauses_with_siglum('C¹ B² y; Sᵉ z') == [
        ('Be', True, 'C¹ B² y', 'C¹'), ('Be', True, 'C¹ B² y', 'B²'), ('Se', False, 'Sᵉ z', 'Sᵉ')]
    # since Kᵉ is collated (DECIDE 1 of PLAN-khmer-fase3.md) it is the Cambodian witness
    assert notas_xml.clauses_with_siglum('Kᵉ y') == [('Ke', False, 'Kᵉ y', 'Kᵉ')]


def test_el_sandhi_de_elision_no_es_lectura():
    """Jorge, 2026-10-16: "so agāravo = s'agāravo = sagāravo"."""
    assert col.is_elision('so agāravo', 'sagāravo')
    assert col.is_elision('yena upaṭṭhānasālā', 'yenupaṭṭhānasālā')
    assert col.is_elision("so agāravo", "s'agāravo")
    assert not col.is_elision('so agāravo', 'sagāravā')
    assert not col.is_elision('nu kho', 'pana')
    # Jorge, 2026-10-19: INITIAL vowel elision also preserves reading identity:
    # `ahaṃ` → `'ham` (or `ham`; apostrophe is notation only)
    assert col.is_elision('ahaṃ', "'ham")
    assert col.is_elision('ahaṃ', 'ham')
    assert col.is_elision('ahaṃ', 'haṃ')
    assert col.is_elision('bho ayaṃ', 'bho yaṃ')
    assert not col.is_elision('ahaṃ', 'aham')   # niggahīta only, no elision
    assert not col.is_elision('ahaṃ', 'naṃ')
    # not all elision is valid (Geiger): exclude privative `a-` and verbs
    assert not col.is_elision('akusalā', 'kusalā')
    assert not col.is_elision('apucchi', 'pucchi')
    assert not col.is_elision('āgacchante', 'gacchante')
    assert not col.is_elision('ahosi', 'hosi')
    assert col.is_elision('iti', 'ti')
    assert col.is_elision('eso', 'so')
    # FINAL vowel apostrophe (`kir' āvuso`) is not excluded from XML (Jorge,
    # 2026-10-28: the 27-Oct rule applied to verification, not XML)
    assert not col.is_elision('kira', 'kir')
    assert not col.is_elision('vivicceva', 'viviccev')
    assert not col.is_elision('Tena', 'ten')
    assert not col.is_elision('tatrupapattiyā', 'tatr uppattiyā')
    assert not col.is_elision('bhāsitaṃ', 'bhāsitam')
    assert col.is_elision('ayamāyasmā', 'yamāyasmā')


def test_la_grafia_se_anota_si_las_otras_tres_coinciden():
    """Follow Jackson: "when Be Ce Se agree against Ee" (Jorge, 2026-10-16)."""
    import collate
    V = collate.Variant
    v = V(3, 'kusinārāyaṃ', {'Ce': 'kusiṇārāyaṃ', 'Ee': 'kusiṇārāyaṃ', 'Se': 'kusiṇārāyaṃ'})
    assert col._all_against_the_base(v, 'kusiṇārāyaṃ')
    v = V(3, 'kusinārāyaṃ', {'Ce': 'kusiṇārāyaṃ', 'Ee': 'kusiṇārāyaṃ'})
    assert not col._all_against_the_base(v, 'kusiṇārāyaṃ')


def test_el_tipo_de_cambio_de_una_grafia():
    """Record the first case of each type per witness and book (Jorge, 2026-10-16, "b")."""
    assert col.spelling_kind('kusinārāyaṃ', 'kusiṇārāyaṃ') == 'n→ṇ'
    assert col.spelling_kind('paṭipadā', 'patipadā') == 'ṭ→t'


def test_la_union_que_solo_cambia_la_juntura_no_es_lectura():
    """Jorge, 2026-10-16: never contrast contracted readings against full VRI
    equivalents; permit only junction effects, only at the junction."""
    assert col.only_juncture('dibbaṃ vaṇṇaṃ', 'dibbavaṇṇaṃ')
    assert col.only_juncture('ārāmaṃ gatassa', 'ārāmagatassa')
    assert col.only_juncture('ca pime', 'cāpime')
    assert not col.only_juncture('ayampi', 'ayaṃ hi')            # pi / hi: another word
    assert not col.only_juncture('mayāva', 'mayā vā')            # va / vā: another particle
    assert not col.only_juncture('doṇapākakuraṃ', 'doṇapākaṃ sudaṃ')


def test_el_throughout_no_demostrado_queda_en_su_sitio(monkeypatch):
    """Option "b" (Jorge, 2026-10-16): if only `throughout` fails, retain the
    note locally without it. Other failures or non-`throughout` witnesses
    are set aside as usual."""
    import collate as co
    import foureditions.apparatus.collated as c
    reason = '`throughout`: la lectura solo se demuestra en 40 de sus otras 46 apariciones'
    assert c.stays_in_place(reason, 'pts', ('pts', 'thai'))
    assert not c.stays_in_place(reason, 'bjt', ('pts', 'thai'))
    assert not c.stays_in_place('ningún camino lo reconstruye', 'pts', ('pts',))
    assert not c.stays_in_place('', 'pts', ('pts',))
    monkeypatch.setattr(c, 'THROUGHOUT_SITE_ONLY', False)
    assert not c.stays_in_place(reason, 'pts', ('pts',))
    v = co.Variant(position=3, base='kevaṭṭa', readings={'pts': 'kevaddha', 'thai': 'kevaddha'},
                    always=('pts', 'thai'))
    w = c.without_throughout(v, 'k', {('k', 'pts')})
    assert w.always == ('thai',) and w.readings == v.readings
    assert c.without_throughout(v, 'otra', {('k', 'pts')}) is v


def test_las_unidades_del_thag_y_el_thig_van_en_orden_de_la_vri_y_sin_duplicadas():
    """Thī follows Thai numbering, not paragraph order: unsorted 12.1 consumes
    13.1; six duplicates are not distinct poems (Jorge, 2026-10-18)."""
    thag = col.units_of('s0508m')
    thig = col.units_of('s0509m')
    assert len(thag) == 264 and len(thig) == 73
    assert thag[0]['id'] == 'Thag 1.1' and thag[-1]['id'] == 'Thag 21.1'
    ids = [u['id'] for u in thig]
    assert 'Thig 12.1' in ids and 'Thig 13.1' in ids
    assert ids.index('Thig 12.1') < ids.index('Thig 13.1')
    assert not any('duplicada:' in ' '.join(u.get('flags') or []) for u in thig)
    def pair(u):
        p = (u.get('cst') or {}).get('paragraph') or '0'
        return int(str(p).split('-')[0].split('.')[0])
    assert all(pair(a) <= pair(b) for a, b in zip(thig, thig[1:]))


def test_la_confusion_visual_solo_aparta_el_4_1_de_la_bjt_con_un_par_del_conjunto():
    """Criterion (a): 4–1, outlier BJT, a reading rather than omission,
    at least two syllables, nonparticle, exactly one closed-set pair.
    Retain readings without 4–1 agreement (Jorge, 2026-10-18)."""
    import collate as co

    def v(lecturas, base='sucindhara'):
        return co.Variant(position=0, base=base, readings=lecturas)

    r = col._confusion_visual(v({'Ce': 'suvindhara'}), {'puntajes': {'Ce': 0.91}})
    assert r is not None
    assert 'cingalés' in r[0] and 'c~v' in r[0]
    assert r[2] == 0.91
    # pair outside the set: retain
    assert col._confusion_visual(v({'Ce': 'suvandhara'}), {}) is None
    # particles and single syllables: excluded
    assert col._confusion_visual(v({'Ce': 'teva'}, 'te ca'), {}) is None
    assert col._confusion_visual(v({'Ce': 'ha'}, 'sa'), {}) is None
    # PTS/Thai use the Burmese set; Ms does not
    for ed in ('Ee', 'Se'):
        assert col._confusion_visual(v({ed: 'suvindhara'}), {}) is not None
    assert col._confusion_visual(v({'Ms': 'suvindhara'}), {}) is None
    # another principal disagreement, even omission, defeats 4–1
    assert col._confusion_visual(v({'Ce': 'suvindhara', 'Ee': ''}), {}) is None
    assert col._confusion_visual(v({'Ce': 'suvindhara', 'Se': 'suvindhara'}), {}) is None
    # VRI base reading is never discarded within a note
    assert col._confusion_visual(v({'Ee': 'suvindhara', 'Se': 'suvindhara',
                                    'Ce': 'suvindhara', 'Ms': 'suvindhara'}), {}) is None
    # VRI apparatus is not a fifth reading
    assert col._confusion_visual(v({'Ce': 'suvindhara', 'vri-vl': 'x'}), {}) is not None
    # exactly one pair: `tapa`/`hava` (t/h + p/v) is excluded
    assert col._confusion_visual(v({'Ce': 'tapa'}, 'hava'), {}) is None


#: the form lines these tests were written with (`blacklist.txt` before 2026-11-24, when Jorge had
#: it rebuilt from the Dictionary of Pāli alone): the mechanism is tested on them, not the file
_OLD_FORMS = """cattaro (wr) cattāro (DoP)
bhagava (wr) bhagavā (Geiger 96.1)
ṭhana (wr) ṭhāna (see DoP 'ṭhāna')
ettavatā (wr)  ettāvatā (See DoP)
saṅkhara (wr) saṅkhāra*
viññana (wr) viññāṇa
-tva
"""


@pytest.fixture
def old_forms(tmp_path, monkeypatch):
    p = tmp_path / 'blacklist.txt'
    p.write_text(_OLD_FORMS, encoding='utf-8')
    monkeypatch.setattr(col, 'BLACKLIST', str(p))
    monkeypatch.setattr(col, '_BLACKLIST', None)


def test_la_blacklist_aparta_solo_las_formas_erroneas(old_forms):
    """Jorge, 2026-10-19: `blacklist.txt` words do not enter XML.
    Entries now identify exact case-insensitive forms, without prefixes."""
    assert col._set_aside_blacklist('cattaro') == ('cattaro', 'cattāro')
    assert col._set_aside_blacklist('Cattaro') == ('cattaro', 'cattāro')
    assert col._set_aside_blacklist('cattāro') is None
    assert col._set_aside_blacklist('bhagava') == ('bhagava', 'bhagavā')
    assert col._set_aside_blacklist('bhagavā') is None
    assert col._set_aside_blacklist('ṭhana') == ('ṭhana', 'ṭhāna')
    assert col._set_aside_blacklist('ettavatā') == ('ettavatā', 'ettāvatā')
    assert col._set_aside_blacklist('saṅkhara') == ('saṅkhara', 'saṅkhāra*')
    assert col._set_aside_blacklist('viññana') == ('viññana', 'viññāṇa')
    # blacklist `-tva`: any word ending -tva, only at its end
    assert col._set_aside_blacklist('katva') == ('-tva', '')
    assert col._set_aside_blacklist('bhavitva sato') == ('-tva', '')
    assert col._set_aside_blacklist('katvā') is None
    assert col._set_aside_blacklist('tvaṃ') is None
    # exact forms do not exclude inflections: no prefix matching
    assert col._set_aside_blacklist('viññanaṃ') is None
    assert col._set_aside_blacklist('saṅkharā') is None
    assert col._set_aside_blacklist('saṅkharitvā') is None


def test_la_blacklist_de_una_forma_valida_solo_cae_en_4_1():
    """Jorge, 2026-10-19: valid vocative `bhagava` is excluded only as the
    outlier reading in a 4–1 case."""
    import collate
    v = collate.Variant(1, 'bhagavā', {'Ee': 'bhagava'}, {}, ())
    assert col._blacklist_4_1(v, 'Ee')
    assert not col._blacklist_4_1(v, 'Ce')
    v32 = collate.Variant(1, 'bhagavā', {'Ee': 'bhagava', 'Se': 'bhagava'}, {}, ())
    assert not col._blacklist_4_1(v32, 'Ee')


def test_toda_entrada_de_la_blacklist_exige_4_1(old_forms):
    """The 4–1 condition applies to all entries, not only `bhagava`."""
    import collate
    v = collate.Variant(1, 'cattāro', {'Ee': 'cattaro'}, {}, ())
    assert col._blacklist_set_aside(v, 'Ee', 'cattaro') == ('cattaro', 'cattāro')
    v32 = collate.Variant(1, 'cattāro', {'Ee': 'cattaro', 'Ce': 'cattaro'}, {}, ())
    assert col._blacklist_set_aside(v32, 'Ee', 'cattaro') is None
    assert col._blacklist_set_aside(v, 'Ce', 'cattaro') is None


def test_las_listas_del_dop_apartan_sin_4_1():
    """Jorge, 2026-10-19: Ce/Ee/Se lists bypass 4–1; require literal reading
    identity with our edition."""
    assert col._dop_set_aside('Ee', 'thig', 'iṅghāḷakhuyā')
    assert col._dop_set_aside('Ce', 'thig', 'iṅghāḷakhuyā')
    assert col._dop_set_aside('Se', 'thig', 'iṅghāḷakhuyā')
    assert col._dop_set_aside('Ee', 'thig', 'iṅgālakhuyā') is None
    assert col._dop_set_aside('Ee', 'an', 'anācārī')
    assert col._dop_set_aside('Ee', 'an', 'ārācārī') is None
    # Ce entry also applies to Ee: its edition set is Ce and Ee
    assert col._dop_set_aside('Ee', 'sn', 'aḍḍhaṭṭharatanaṃ')
    # sandhi: reading iṅghāḷakhuyāva, form iṅghāḷakhuyā
    assert col._dop_set_aside('Se', 'thig', 'iṅghāḷakhuyāva')
    assert col._dop_set_aside('Ee', 'thig', 'iṅghāḷakhuyāva')


def test_el_xml_elide_solo_las_palabras_de_mas_de_12():
    """Jorge, 2026-10-19: XML elision only above 12 characters; PDF unchanged.

    `test_compuestos.py` tests segmentation with fabricated lexicon and,
    when available, six DPD cases. Here require whole short words while
    preserving PDF elision.
    """
    import tex
    assert tex.elide_xml('dukkhā', 'dukkhaṃ') == 'dukkhaṃ'          # 7
    # fourteen letters: DPD segments by words; without it, use previous elision.
    # Short words must never be elided.
    assert tex.elide_xml('paccekasambuddho', 'paccekabuddho') in (
        'paccekabuddho', '-ab-')
    assert tex.elide('dukkhā', 'dukkhaṃ') == '-khaṃ'                # PDF unchanged


def test_en_el_xml_dos_letras_no_se_eliden(monkeypatch):
    """Jorge, 2026-10-27: `chasvevābhijātīsu] Eᵉ -ssevābhijātisu` should start
    at cha. Extend XML to the edge when at most two Pāli letters remain;
    PDF retains its one-or-zero rule."""
    import foureditions.apparatus.compounds as compounds
    import tex
    monkeypatch.setattr(compounds, 'abbreviate', lambda b, l: None)
    monkeypatch.setattr(compounds, 'decision', lambda b, l: None)
    assert tex.elide_xml('chasvevābhijātīsu', 'chassevābhijātisu') == 'chassevābhijātisu'
    assert tex.elide_xml('abhikkamasseva', 'abhikkamayeva') == '-ayeva'
    assert tex.elide('chasvevābhijātīsu', 'chassevābhijātisu') == '-ssevābhijātisu'


def test_las_clases_del_aparato_estan_calibradas_en_la_tabla():
    """The reliability table names its classes as `_kind` does. A class missing from
    `table['clases']` takes the branch of the uncalibrated apparatus reports and is set aside
    without a score: on 2026-12-13 the rebuilt table said `inserts …pe…`, the code still looked
    up `inserts pe`, and nearly every abbreviation left the XML."""
    import foureditions.apparatus.collated as c
    table = c._reliability_table()
    witness = {'lectura': {'lectura': 'x'}, 'omisión': {'silencio': 'om.'},
               'inserts …pe…': {'silencio': 'abbr.'}}
    for expected, t in witness.items():
        kind = c._kind({'lema': 'y', 'testigos': {'Se': t}}, 'Se')
        assert kind == expected
        assert kind in table['clases']
    assert {'adición (inserts X)', 'in full'} <= set(table['clases'])
    assert {k.split('|')[0] for k in table['celdas']} == set(table['clases'])
    assert c.puntaje('inserts …pe…', 'silencio', 'apoyada') >= c.THRESHOLD


def test_rehacer_una_clase_de_la_tabla_no_toca_las_demas(tmp_path, monkeypatch):
    """docs/PLAN-omisiones.md, phase 4: the omissions were measured again; the readings keep the
    cells, and every cell the mean, they had."""
    import json
    from foureditions.verification import calibration as cal
    path = tmp_path / 'fiabilidad.json'
    before = {'media': 0.96, 'suavizado': 20, 'clases': ['lectura', 'omisión'],
              'celdas': {'lectura|x|y': [50, 49], 'omisión|silencio|vieja': [40, 10]}}
    path.write_text(json.dumps(before), encoding='utf-8')
    monkeypatch.setattr(cal, 'TABLE', str(path))
    row = {'clase': 'omisión', 'forma': 'silencio', 'literal': 'nueva', 'valida': True}
    rows = [row] * 90 + [{**row, 'valida': False}] * 10 + [{**row, 'clase': 'lectura'}] * 5
    cal.write_class(rows, 'omisión', ['DN 9'], (1,))
    after = json.loads(path.read_text(encoding='utf-8'))
    assert after['celdas'] == {'lectura|x|y': [50, 49], 'omisión|silencio|nueva': [100, 90]}
    assert after['media'] == 0.96 and after['rehechas']['omisión']['afirmaciones'] == 100
    with pytest.raises(SystemExit):                       # too few to calibrate: nothing is written
        cal.write_class(rows[:50], 'omisión', ['DN 9'], (1,))
    assert json.loads(path.read_text(encoding='utf-8')) == after


def test_la_vara_acepta_las_notas_unidas_y_las_omisiones_cortadas():
    """docs/PLAN-omisiones.md, D4: since the editions are collated apart, a note spans what varies
    in any of its witnesses and a silence is cut where another's note begins; both are true."""
    import types
    from foureditions.alignment.collate import Variant
    from foureditions.verification import calibration as cal
    from foureditions.verification.ground_truth import Alteration
    base = 'eko dve tayo cattāro pañca'.split()

    def valid(sig, v, *others, alterations):
        book = types.SimpleNamespace(alterations=alterations)
        return cal._valid(book, v, sig, base, cal.silences([v, *others]))
    se, ee = Alteration('Se', 'respelling', 1, 2, 'dvi', 'entrada'), \
        Alteration('Ee', 'respelling', 1, 3, 'dvi tisso', 'entrada')
    joined = Variant(3, 'dve tayo', {'Se': 'dvi tayo', 'Ee': 'dvi tisso'}, {})
    assert valid('Se', joined, alterations=[se, ee]) == (True, '')
    # alone, or with nothing in the note that varies there, the lemma is still too wide
    assert not valid('Se', Variant(3, 'dve tayo', {'Se': 'dvi tayo'}, {}), alterations=[se, ee])[0]
    wide = Variant(4, 'dve tayo cattāro', {'Se': 'dvi tayo cattāro', 'Ee': 'dvi tisso cattāro'}, {})
    assert not valid('Se', wide, alterations=[se, ee])[0]
    # an omission of two words in two notes; told only in part, it is still split
    gone = [Alteration('Se', 'omision', 1, 3, '', 'entrada')]
    one, two = Variant(2, 'dve', {'Se': ''}, {}), Variant(3, 'tayo', {'Se': ''}, {})
    assert valid('Se', one, two, alterations=gone) == valid('Se', two, one, alterations=gone) == (True, '')
    assert not valid('Se', one, alterations=gone)[0]


def test_una_celda_sin_casos_nuevos_conserva_los_que_tenia(tmp_path, monkeypatch):
    """Without them, a reading the witness contradicts took the score of the true ones."""
    import json
    from foureditions.verification import calibration as cal
    path, other = tmp_path / 'fiabilidad.json', tmp_path / 'otra.json'
    path.write_text(json.dumps({'celdas': {'lectura|x|base': [50, 1], 'lectura|x|poca': [9, 1],
                                           'lectura|x|sí': [40, 1]}}), encoding='utf-8')
    monkeypatch.setattr(cal, 'TABLE', str(path))
    row = {'clase': 'lectura', 'forma': 'x', 'literal': 'sí', 'valida': True}
    rows = [row] * 60 + [{**row, 'literal': 'base'}] * 3 + [{**row, 'literal': 'poca'}] * 2
    before = path.read_text(encoding='utf-8')
    table = cal.write_table(rows, ['DN 9'], (1,), str(other))
    assert table['celdas'] == {'lectura|x|base': [50, 1], 'lectura|x|poca': [2, 2], 'lectura|x|sí': [60, 60]}
    assert table['conservadas'] == ['lectura|x|base']
    assert path.read_text(encoding='utf-8') == before and json.loads(other.read_text(encoding='utf-8')) == table


def test_las_unidades_que_juzgan_la_tabla_no_la_hacen():
    from foureditions.alignment.collate import ee_out_of_scope
    from foureditions.verification import calibration as cal
    fitted = cal.SAMPLE + cal.SAMPLE_OTHER
    assert not set(cal.HELD_OUT) & set(fitted) and cal.HELD_OUT_SEED not in cal.SEEDS
    assert not any(ee_out_of_scope(u) for u in fitted + cal.HELD_OUT)


def test_una_adicion_sin_confirmar_no_cruza_el_umbral_con_las_confirmadas():
    """2026-12-13: with few fabricated cases of its own, an unconfirmed addition took the score
    of the whole class, where the confirmed ones rule, and 4,040 entered as reliable."""
    import foureditions.apparatus.collated as c
    k = 'adición (inserts X)'
    for form in ('otro número de palabras (±1)', 'lectura dos o más palabras más larga que el lema'):
        assert c.puntaje(k, form, c.CHECKED) >= c.THRESHOLD
        for literal in ('empate caliente', 'ni una ni otra', 'el testigo trae lo de la base',
                        'sin contexto', 'never fabricated'):
            assert c.puntaje(k, form, literal) < c.THRESHOLD
    # the other classes keep the fallback to the whole class
    assert c.puntaje('in full', 'otro número de palabras (±1)', 'sin contexto') >= c.THRESHOLD


def test_la_nota_con_app_se_reconoce_entera():
    """Nested `<app>` must not split note recognition; otherwise `verify`
    loses the start and all claims fail."""
    import foureditions.verification.verify as v
    raw = ('<note type="collation" n="1" q="0.99">Sᵉ x'
           '<app lemma="x" base-position="7"><rdg wit="Se" reading="x"/></app>'
           '</note>')
    m = v._OURS.search(raw)
    assert m is not None and m.group(0) == raw


def test_el_visor_reconoce_inserts_pe_con_puntos_suspensivos():
    """Viewer must classify `insert …pe…` as abbreviation, not addition
    of a reading `…pe…`."""
    import foureditions.apparatus.xml_notes as notas_xml
    assert notas_xml._kind('Cᵉ Eᵉ insert …pe…', False) == 'inserts …pe…'
    assert notas_xml._kind('Eᵉ inserts …pe…', False) == 'inserts …pe…'
    assert notas_xml._kind('Eᵉ inserts pe', False) == 'inserts …pe…'


def test_una_entrada_con_guion_de_la_blacklist_no_exige_4_1(old_forms):
    """Jorge, 2026-10-23: `-tva` is always wrong; hyphen denotes the general suffix."""
    import collate
    v32 = collate.Variant(1, 'katvā', {'Ee': 'katva', 'Ce': 'katva'}, {}, ())
    assert col._blacklist_set_aside(v32, 'Ee', 'katva') == ('-tva', '')
    assert col._blacklist_set_aside(v32, 'Ce', 'katva') == ('-tva', '')


def test_una_adicion_de_mas_de_tres_palabras_queda_sin_nota():
    """Jorge, 2026-10-23: at most three extra words constitute addition;
    more indicate structural difference (MN 82 §297)."""
    n = {'lema': 'pabbajjāya', 'testigos': {
        'Ce': {'lectura': 'pabbajjāyāti atha kho raṭṭhapālassa kulaputtassa'},
        'Ee': {'lectura': 'pabbajjāya atha kho'},
        'Se': {'silencio': 'om.'}}}
    assert col.extra_words(n, 'Ce') == 4 > col.MAXIMUM_ADDITION
    assert col.extra_words(n, 'Ee') == 2 <= col.MAXIMUM_ADDITION
    assert col.extra_words(n, 'Se') == 0


def test_la_blacklist_local_se_lee_por_lectura_unidad_y_sitio(tmp_path, monkeypatch):
    """Jorge, 2026-10-24: `LECTURA:UNIDAD|SITIO` in `blacklist.txt` applies
    only to that note; use `passage@position` (`482@186`) or `@position`,
    never XML note number or passage-relative note ordinal (`482.8`, shifted
    by changed note membership on 2026-10-28). Exclude global entries/comments."""
    import foureditions.apparatus.collated as col
    f = tmp_path / 'blacklist.txt'
    f.write_text('cattaro (wr) cattāro (DoP)\n-tva\n'
                 '# Cᵉ DN 11 nota 10: comentario\n'
                 'Kevaḍḍha:DN 11|482@1203\n'
                 'vatthuparikammaṃ  vatthuparikiraṇaṃ:DN 1|@186\n', encoding='utf-8')
    monkeypatch.setattr(col, 'BLACKLIST', str(f))
    monkeypatch.setattr(col, '_BLACKLIST_LOCAL', None)
    monkeypatch.setattr(col, '_BLACKLIST', None)
    assert col.blacklist_local() == {('kevaḍḍha', 'DN 11', '482@1203'),
                                     ('vatthuparikammaṃ vatthuparikiraṇaṃ', 'DN 1', '@186')}
    assert col.local_key('kevaḍḍha', 'DN 11', '482@1203') in col.blacklist_local()
    assert col.local_key('kevaḍḍha', 'DN 11', '482@1204') not in col.blacklist_local()
    assert [m for m, _ in col.blacklist()] == ['cattaro', '-tva']
    assert col.site_of({'clave': '482.8', 'posicion': 1203}) == '482@1203'
    assert col.site_of({'clave': '2.1.3', 'posicion': 9}) == '2.1@9'       # Khp
    assert col.site_of({'clave': None, 'posicion': 186}) == '@186'


def test_el_dpd_se_busca_dentro_del_proyecto(monkeypatch):
    """Jorge, 2026-12-09: «por diseño, no debería llamar a algún repositorio externo» y
    «DPD ahora vive aquí» (`data/dpd/`). Without `FOUREDITIONS_DPD` every route is the
    in-memory copy or a file of the project; the lexicon, `criterion_b` and the
    fingerprint of the regeneration all name the same file. What is opened is its copy in
    memory (Jorge, 2026-12-26)."""
    from foureditions.config import ram
    from foureditions.apparatus import compounds
    from foureditions.config.runtime import workspace_root
    from foureditions.verification import criterion_b
    monkeypatch.delenv('FOUREDITIONS_DPD', raising=False)
    monkeypatch.delenv('FOUREDITIONS_CONFIG', raising=False)
    root = os.path.join(os.path.abspath(workspace_root()), '')
    routes = compounds._dpd_routes()
    assert routes
    assert all(p == '/dev/shm/dpd.db' or os.path.abspath(p).startswith(root) for p in routes)
    usables = [p for p in routes if os.path.isfile(p) and os.path.getsize(p)]
    assert compounds.dpd_path() == (usables[0] if usables else routes[0])
    assert criterion_b.DPD == compounds.dpd_path()
    assert col.entries_fingerprint(['regenerate', '--all'])['DPD'] == \
        col._fingerprint_of([compounds.dpd_path()], False)
    if usables:                                   # the dictionary is installed here
        monkeypatch.setattr(compounds.LEXICON, '_connection', None)
        monkeypatch.setattr(compounds.LEXICON, '_seen', False)
        monkeypatch.setattr(compounds.LEXICON, '_known', {})
        assert compounds.LEXICON.known('cittassa')
        # resolved paths: data/dpd/dpd.db may be a link to another copy (Jorge, 2026-12-13:
        # «en vez de copiar dpd.db, crea un enlace al otro dpd.db»), and SQLite names its target
        assert [os.path.realpath(row[2]) for row in
                compounds.LEXICON._db().execute('PRAGMA database_list')] \
            == [os.path.realpath(ram.dictionary(usables[0]))]


def test_la_regeneracion_trabaja_aparte_y_publica_solo_al_terminar(tmp_path, monkeypatch):
    """Jorge, 2026-10-27: work can continue during regeneration. Published
    data remains stable while building; success publishes changed files
    and removes old records; failure publishes nothing."""
    import subprocess
    root = tmp_path
    (root / 'tipitaka-collated').mkdir()
    (root / 'informes').mkdir()
    (root / 'tipitaka-collated' / 's1.mul.xml').write_text('viejo')
    (root / 'tipitaka-collated' / 's2.mul.xml').write_text('igual')
    (root / 'informes' / 'notas-del-xml.json').write_text('{}')
    (root / '.cache-cotejo' / 'vieja').mkdir(parents=True)
    monkeypatch.setattr(col, 'ROOT', str(root))
    monkeypatch.setenv('FOUREDITIONS_HOME', str(root))
    from foureditions.apparatus import compounds
    monkeypatch.setattr(compounds.LEXICON, 'known', lambda _: True)
    monkeypatch.setattr(col, 'REGENERATION', str(root / '.regeneracion'))
    seen = {}

    def corre(cmd, env):
        outputs = env['FOUREDITIONS_SALIDAS']
        seen['publicado_durante'] = (root / 'tipitaka-collated' / 's1.mul.xml').read_text()
        with open(os.path.join(outputs, 'tipitaka-collated', 's1.mul.xml'), 'w') as fh:
            fh.write('nuevo')
        with open(os.path.join(outputs, 'informes', 'notas-del-xml.json'), 'w') as fh:
            fh.write('{"a": 1}')
        (root / '.cache-cotejo' / 'nueva').mkdir()
        with open(os.path.join(outputs, 'cotejo-vigente'), 'w') as fh:
            fh.write('nueva')
        return subprocess.CompletedProcess(cmd, seen.get('rc', 0))

    monkeypatch.setattr(subprocess, 'run', corre)
    seen['rc'] = 3
    assert col.regenerate_separately(['--todos']) == 3
    assert (root / 'tipitaka-collated' / 's1.mul.xml').read_text() == 'viejo'
    assert (root / '.cache-cotejo' / 'vieja').is_dir()
    import shutil
    shutil.rmtree(root / '.cache-cotejo' / 'nueva')
    seen['rc'] = 0
    before = os.path.getmtime(root / 'tipitaka-collated' / 's2.mul.xml')
    assert col.regenerate_separately(['--todos']) == 0
    assert seen['publicado_durante'] == 'viejo'
    assert (root / 'tipitaka-collated' / 's1.mul.xml').read_text() == 'nuevo'
    assert os.path.getmtime(root / 'tipitaka-collated' / 's2.mul.xml') == before
    assert (root / 'informes' / 'notas-del-xml.json').read_text() == '{"a": 1}'
    assert sorted(os.listdir(root / '.cache-cotejo')) == ['nueva']
    assert not (root / '.regeneracion').exists()


def test_lo_publicado_cruza_de_la_ram_al_disco(tmp_path, monkeypatch):
    """Regenerate in RAM (`/dev/shm`), publish on disk: `os.replace` cannot
    cross filesystems (EXDEV), so copy beside the destination, then rename.
    Persist only newly created collation records."""
    import errno
    new, old = tmp_path / 'nuevo', tmp_path / 'viejo'
    new.write_text('B')
    old.write_text('A')
    real = os.replace
    calls = []

    def cruza(a, b):
        calls.append(a)
        if len(calls) == 1:
            raise OSError(errno.EXDEV, 'otro sistema de archivos')
        return real(a, b)
    monkeypatch.setattr(os, 'replace', cruza)
    col._publish(str(new), str(old))
    assert old.read_text() == 'B' and not new.exists()
    monkeypatch.setattr(os, 'replace', real)
    monkeypatch.setattr(col, 'ROOT', str(tmp_path))
    monkeypatch.setenv('FOUREDITIONS_HOME', str(tmp_path))
    monkeypatch.setattr(col, 'REGENERATION', str(tmp_path / 'ram'))
    (tmp_path / 'ram' / 'cache-cotejo' / 'h').mkdir(parents=True)
    (tmp_path / 'ram' / 'cache-cotejo' / 'h' / 'DN_1.pkl').write_bytes(b'x')
    assert col._dump_cache('h') == 1
    assert (tmp_path / '.cache-cotejo' / 'h' / 'DN_1.pkl').read_bytes() == b'x'
    assert col._dump_cache('h') == 0              # already present: do not rewrite


def test_lo_del_aparato_de_la_vri_va_tambien_por_su_sigla():
    """`notas-del-xml.json` stores VRI apparatus under `Be-vl` plus `proved`
    sigla (`C¹`, `Kᵉ`…), marked `de`. Omit sigla supporting two different
    readings in the same note (2026-10-28)."""
    note = {'testigos': {'vri-vl': {'lectura': 'anubaddhā'}, 'vri-vl2': {'lectura': 'anubandha'},
                         'pts': {'lectura': 'anubaddhā'}},
            'siglas_vri': {'vri-vl': ['B¹', 'C¹'], 'vri-vl2': ['C¹', 'Kᵉ']}}
    out = col.readings_of(note)
    assert out['Be-vl']['lectura'] == 'anubaddhā' and 'de' not in out['Be-vl']
    assert out['B¹'] == {**out['Be-vl'], 'de': 'Be-vl'}
    assert out['Kᵉ']['lectura'] == 'anubandha' and out['Kᵉ']['de'] == 'Be-vl2'
    assert 'C¹' not in out


def test_ninguna_nota_de_titulo_empieza_en_el_cuerpo():
    """Notes inside VRI heading paragraphs must not have written lemmas
    starting outside headings (DN 2 "pakkamiṃ makkhaligosālavādo] C¹ Kᵉ
    pakkāmiṃ" incorrectly used a body-word reading; 2026-10-28). Since 2026-12-11 a reading on
    a title is a reading like any other (`collated.TITLES_AS_READINGS`, Jorge: «que sean lecturas
    como cualquier otra»): such a note goes in, and this holds only under the old rule."""
    if col.TITLES_AS_READINGS:
        pytest.skip('títulos como lecturas (2026-12-11): la nota que empieza en el cuerpo entra')
    import glob
    import re
    bad = []
    for f in sorted(glob.glob(os.path.join(col.TARGET, 's0*.mul.xml'))):
        with open(f, encoding='utf-16') as fh:
            x = fh.read()
        # heading lemmas may begin in the preceding consecutive heading (`5. Aññatitthiya-
        # peyyālavaggo` + `1. Rāgavirāgasuttaṃ`): include adjoining headings
        consecutive, end = '', -1
        for p in re.finditer(r'<p rend="(?:subhead|centre|title)"[^>]*>(.*?)</p>', x, re.S):
            title = re.sub(r'<[^>]+>', '', re.sub(r'<note\b.*?</note>', '', p.group(1), flags=re.S))
            consecutive = (consecutive if x[end:p.start()].strip() == '' else '') + ' ' + title
            end = p.end()
            for m in re.finditer(r'<note type="collation"[^>]*>([^<\]]*)\] ', p.group(1)):
                if m.group(1).split()[0].lower() not in consecutive.lower():
                    bad.append((os.path.basename(f), m.group(1)))
    assert not bad, bad[:5]


def test_el_mahasangiti_se_escribe_me_solo_en_el_texto_de_la_nota():
    """Jorge, 2026-10-30: visible XML uses `Mᵉ`; attributes retain `Ms`."""
    import foureditions.apparatus.xml_notes as notas_xml
    note = {'testigos': {'Ms': {'lectura': 'sato'}}, 'lema': 'satova', 'posicion': 3,
            'citas': {'Ms': 'dn1:1.1'}}
    x = col.entry_note(1, note, 'Cᵉ Ms sato; Ms absent', {})
    text = x.split('>', 1)[1].split('<app', 1)[0]
    assert text == 'Cᵉ Mᵉ sato; Mᵉ absent'
    assert 'wit="Ms"' in x and 'Mᵉ' not in x.split('<app', 1)[1]
    assert [e for e, *_ in notas_xml.clauses_with_siglum(text)] == ['Ce', 'Ms', 'Ms']


def test_el_thag_y_el_thig_tienen_su_grupo_y_su_pagina_en_el_bjt():
    """Until 2026-10-31, these files fell under volumeless `kn`, omitting `Ce=`."""
    import bjt
    assert not [n for n in bjt._names() if col.bjt_group(n) == 'kn']
    assert [col.bjt_group(n) for n in ('kn-thag', 'kn-thag-11', 'kn-thig')] == [
        'kn-thag', 'kn-thag', 'kn-thig']
    assert col.bjt_page('kn-thag-11:200') == '1.200' and col.bjt_page('kn-thig:46') == '1.46'
    assert col.facsimile_attribute('Thig', '', '1.46') == {'Ce-facs': 'bjt:kn-thig:46'}


def test_la_lectura_de_la_pts_se_escribe_como_esta_impresa():
    """`collated.PRINTED_FORM` (2026-10-31): restore PTS apostrophe positions
    in comparison readings (`panudāyi`, `khohaṃ`) by searching the cited page.
    Leave absent/ambiguous forms unchanged; only PTS-only clauses qualify."""
    import foureditions.apparatus.collated as C
    assert C.pts_printed_form('panudāyi', 'MN II 8') == 'pan’ udāyi'
    # collation splits printed `kho 'haṃ` into `kho ahaṃ`
    assert C.pts_printed_form('khohaṃ', 'DN III 6') == 'kho ’haṃ'
    assert C.pts_printed_form('nadaexistente', 'MN II 8') is None
    note = {'testigos': {'Ee': {'lectura': 'panudāyi'}, 'Ce': {'lectura': 'panudāyi'}},
            'paginas': {'Ee': 'MN II 8'}}
    assert C.with_printed_form('Eᵉ panudāyi; Sᵉ absent', note) == 'Eᵉ pan’ udāyi; Sᵉ absent'
    # mixed-edition clauses unchanged: Cᵉ prints no apostrophe
    assert C.with_printed_form('Cᵉ Eᵉ panudāyi', note) == 'Cᵉ Eᵉ panudāyi'


def test_la_marca_de_abreviacion_no_es_una_palabra_impresa():
    """Vin IV 187 prints `(nisīdanti) --pa--. na`: the hyphen-wrapped `pa` is
    Oldenberg's abbreviation mark, so it cannot give the printed form
    `nisīdanti pa na` (PLAN-auditoria-tipitaka-app, F1)."""
    import foureditions.apparatus.collated as C
    assert C.pts_printed_form('nisīdanti pana', 'Vin IV 187') is None
    assert C.pts_printed_form('panudāyi', 'MN II 8') == 'pan’ udāyi'


def test_una_vuelta_parcial_junta_sus_informes_con_los_guardados(tmp_path, monkeypatch):
    """A partial filter round (`--archivos`) writes whole-corpus reports:
    new results replace their files; others retain the preceding round."""
    import foureditions.apparatus.collated as col
    monkeypatch.setattr(col, 'REPORTS_BY_FILE', str(tmp_path / 'inf.pkl'))
    monkeypatch.setattr(col, 'units_of', lambda a: [])
    previos = [{'archivo': 'a', 'v': 1}, {'archivo': 'b', 'v': 1}, {'archivo': 'c', 'v': 1}]
    assert col._join_reports(previos, None) == previos
    together = col._join_reports([{'archivo': 'b', 'v': 2}], {'b'})
    assert together == [{'archivo': 'a', 'v': 1}, {'archivo': 'b', 'v': 2}, {'archivo': 'c', 'v': 1}]


def test_las_unidades_largas_se_cotejan_primero():
    """Parallel scheduling starts with largest VRI units, preventing a single
    large task at the end; retain every unit."""
    ids = ['Khp 1', 'DN 1', 'MN 116']
    order = col._longest_first(ids)
    assert sorted(order) == sorted(ids)
    assert order[0] == 'DN 1' and order[-1] == 'Khp 1'


def test_a_file_that_could_not_be_assembled_stops_the_regeneration(monkeypatch, capsys):
    """2026-11-26: five files failed to assemble in a regeneration and it published the rest
    with those five as they were. A file that fails now stops it: nothing is published."""
    import pytest
    import foureditions.apparatus.collated as c

    def went_on(reports):
        raise AssertionError('the regeneration went on')

    # `manual_report` comes right after the guard: with it rising, the test never reaches
    # the marking, which writes the real `outputs/` (2026-11-26: a first version of this
    # test let `--all` run on past the guard and rewrote CONCORDANCIA.tsv and five XML).
    monkeypatch.setattr(c, 'REVIEW', True)
    monkeypatch.setattr(c, 'manual_report', went_on)
    monkeypatch.setattr(c, '_join_reports', lambda reports, partial: reports)
    monkeypatch.setattr(c, 'run_all', lambda names: [
        {'archivo': 's0101m', 'entradas': 10}, {'archivo': 's0102m', 'error': "KeyError: 'vri'"}])
    assert c._main(['--all']) == 3
    err = capsys.readouterr().err
    assert '1 file(s) could not be assembled: aborting publication' in err
    assert "s0102m: KeyError: 'vri'" in err and 's0101m' not in err
    # with every file assembled, the run goes on
    monkeypatch.setattr(c, 'run_all', lambda names: [{'archivo': 's0101m', 'entradas': 10}])
    with pytest.raises(AssertionError, match='went on'):
        c._main(['--all'])


def test_revision_base_leaves_out_what_an_apparatus_declares(tmp_path):
    """`REVISION-base.md` is `REVISION.md` without the sub-variants (Jorge, 2026-11-27: «que no
    considere a las subvariantes de las ediciones que se cotejan contra VRI, solo el contenido
    base, que es el que debe salir a los XML»): claims of kind «declarada por un aparato (v.l.)»
    and rows of a `*-vl` witness are not counted there; `REVISION.md` counts them as before."""
    from foureditions.apparatus import collated as cl
    vl = cl._VL_KIND

    def row(testigo, clase):
        return {'testigo': testigo, 'unidad': 'MN 1', 'archivo': 's0201m', 'pagina_vri': '1.1',
                'clase': clase, 'dice': 'x', 'antes': 'a', 'lema': 'b', 'estado': 'apartada',
                'nota': '', 'puntaje': 0.5, 'forma': '', 'segunda': '', 'motivo': 'm'}
    reports = [{'archivo': 's0201m', 'entradas': 10,
                'apartadas': [row('Ee', 'lectura'), row('Ee-vl', vl), row('Ce-vl', vl)],
                'revision': {'lectura|confirmada': 7, f'{vl}|confirmada': 5,
                             'lectura|desmentida': 1,
                             'grafía (vya/bya)|afirmaciones apartadas': 2,
                             'calidad|lectura|entra': 7, 'calidad|lectura|fuera': 1,
                             f'calidad|{vl}|entra': 4, f'calidad|{vl}|fuera': 2,
                             f'verdad|{vl}|fuera': 1}}]
    cl.manual_report(reports, target=str(tmp_path))
    full = (tmp_path / 'REVISION.md').read_text(encoding='utf-8')
    base = (tmp_path / 'REVISION-base.md').read_text(encoding='utf-8')
    assert f'| {vl} |' in full and vl not in base
    assert '3 afirmaciones apartadas tienen su fila' in full
    assert '1 afirmaciones apartadas tienen su fila' in base
    assert '| **Total** | 8 | 7 (87.5 %) | 1 | |' in base
    assert 'solo el texto cotejado' in base and 'llamada de la nota al pie' not in base


def test_the_verdict_tables_count_only_verdicts(tmp_path):
    """2026-11-27: the verdict tables added the XML rules' counters (`grafía (vya/bya)|afirmaciones
    apartadas`) to their denominator, so the Vinaya showed 66.7 % confirmed for 80.6 %. Only
    confirmed, contradicted and inconclusive count there; the rules get their own table, and the
    passage from what was scored to what is in the XML adds up."""
    from foureditions.apparatus import collated as cl
    reports = [{'archivo': 'vin01m', 'entradas': 1, 'apartadas': [],
                'revisor': {'Vin I.1|1': {'lecturas': {'Se': {}, 'Ke': {}}}},
                'revision': {'lectura|confirmada': 8, 'lectura|desmentida': 2,
                             'grafía (vya/bya)|afirmaciones apartadas': 10,
                             'calidad|lectura|entra': 12, 'calidad|lectura|fuera': 0}}]
    cl.manual_report(reports, target=str(tmp_path))
    text = (tmp_path / 'REVISION-base.md').read_text(encoding='utf-8')
    assert '| Vinaya | 10 | 80.0 % | 20.0 % | 0.0 % | 20.0 % |' in text
    assert '| grafía (vya/bya) | 10 | 0 |' in text
    assert '| = esperadas | 2 |' in text and '| **en el XML** | **2** |' in text
    assert '| diferencia sin separar | 0 |' in text


def test_remaining_time_counts_words_not_units():
    """The long units go first: the time left is shared out by words, and nothing is said at
    the very start."""
    assert col._remaining_seconds(100, 4, 100) is None
    assert col._remaining_seconds(100, 50, 100) == 100
    assert col._remaining_seconds(100, 100, 100) == 0
    assert col._remaining_seconds(1, 0, 0) is None


def test_una_ausencia_falsa_no_se_publica():
    """The edition's text has the lemma between its neighbours: the silence is set aside with
    `PRESENT`, the note is not written for it, and the card says the edition reads the base."""
    import foureditions.apparatus.collated as c
    from foureditions.apparatus import unknown
    base = ('vutte bhagavantaṃ upasaṅkamitvā bhagavatā saddhiṃ sammodi sammodanīyaṃ kathaṃ '
            'sāraṇīyaṃ vītisāretvā ekamantaṃ nisīdi ekamantaṃ nisinnaṃ').split()
    note = lambda k, lemma, at, s, kind='om.': {
        '_k': k, 'lema': lemma, 'posicion': at, 'testigos': {s: {'silencio': kind}}}
    record = {'lema_base': base, 'notas': [
        note(0, 'sammodi', 6, 'Ee'), note(1, 'sammodi', 6, 'Se'), note(2, 'sammodi', 6, 'Ce')]}
    whole = ' '.join(base).replace('sammodanīyaṃ', 'sammodaniyaṃ').replace('ṃ', 'ṁ')
    txt = {'pts': ' '.join(base).replace('saddhiṃ', 'saddhim'), 'se': ' '.join(base).replace('sammodi ', ''),
           'bjt': whole.replace('sammodi ', 'sammodi …pe… ')}
    excluded = {(0, 'Ee'): ('puntaje 0.59, bajo el umbral 0.93', c.REFUTED_OMISSION, .59, 'silencio')}
    disputed, counts = {(0, 'Ee'): ()}, {}
    c._set_aside_false_absences(record, txt, excluded, disputed, counts)
    assert excluded[(0, 'Ee')][0] == c.PRESENT and not disputed
    assert (1, 'Se') not in excluded             # truly absent: untouched
    assert (2, 'Ce') not in excluded             # one side only, and nothing had refuted it
    assert c.set_aside_editions({'apartan': {'Ee': {'por': c.PRESENT}}}) == []
    assert c.set_aside_editions({'apartan': {'Ee': {'por': 'puntaje 0.59'}}}) == ['Ee']
    assert c.PRESENT.startswith(unknown.FALSE_ABSENCE)
    assert unknown.cause_of(c.PRESENT, 'omisión') == 'base'
    assert unknown.unreliable_of('Ee', 'base', {}, '') is None


def test_a_reading_that_is_not_on_the_page_it_cites_is_set_aside(monkeypatch):
    """It serves to discard, not to affirm (2026-12-28): a missing word sets the reading aside; what the
    page writes otherwise, abbreviates or orders otherwise does not, and without a page nothing is decided."""
    from foureditions.apparatus import collated as c
    from foureditions.alignment.collate import Variant
    from foureditions.sources import raw_map
    page = 'uppanne mūlacīvare …pe… pañcāhā kāretabbaṃ. mā āyasmā evaṃ, saññojana kinnu kho sukhañca ariyā.'.split()
    monkeypatch.setattr(raw_map, 'sheet', lambda sig, ref: (page, []) if ref in ('M I 11', 'M I 12', 'M I 13') else None)
    c._letters_around.cache_clear()
    readings = ['uppanne mūlacīvare pañcāhā', 'māyasmā', 'kiṃ nu kho', 'sukhañca', 'pañcāhā uppanne',
                'pañcāhā paṇṇattivāro', 'pañcāhā paṇṇattivāro', 'pañcāhā paṇṇattivāro', 'pañcāhā paṇṇattivāro', 'pañcāhā paṇṇattivāro']
    pages, checks = ['M I 12'] * 7 + ['M I 13', 'M I 99', None], [None] * 6 + ['literal', None, None, None]
    notes = [{'_k': i, 'lema': 'x', 'posicion': i, 'testigos': {'Ee': {'lectura': r}}, 'paginas': {'Ee': p},
              'direcciones': {'Ee': {'check': k}}} for i, (r, p, k) in enumerate(zip(readings, pages, checks))]
    # what the base's own words do in a long lemma is no word of the edition: they are taken out
    notes.append({'_k': 10, 'lema': 'kāretabbo paṇṇattivāro', 'posicion': 10, 'paginas': {'Ee': 'M I 12'},
                  'testigos': {'Ee': {'lectura': 'kāretabbaṃ paṇṇattivāro'}}, 'direcciones': {}})
    variants = {n['_k']: (Variant(n['posicion'], n['lema'], {'Ee': n['testigos']['Ee']['lectura']}), n['_k'], 1, True)
                for n in notes}
    assert c._on_the_page('saṃyojana', c._page_letters('saññojana'))
    # the `y` after a nasal is not taken: 31 true readings were set aside for it (MN 129, SN 1.49)
    assert c._on_the_page('yāvatā hoti', c._page_letters('dukkhaṃ yāvatā hoti'))
    excluded, counts = {}, {}
    try:
        c._set_aside_not_on_page('MN 2', notes, variants, excluded, {}, {}, counts)
    finally:
        c._letters_around.cache_clear()
    assert list(excluded) == [(5, 'Ee')] and excluded[(5, 'Ee')][0] == c.NOT_ON_PAGE
    assert sum(counts.values()) == 1


def test_the_pe_half_of_a_note_keeps_the_mark_of_a_passage():
    """AN 4.273 (2026-12-24): Eᵉ abbreviates where Cᵉ writes part of the passage, and the note is split
    in two. The half `inserts …pe…` also carries Cᵉ's reading, and must say it is a passage."""
    import re
    import foureditions.apparatus.collated as col
    note = {'lema': 'imehi', 'posicion': 17, 'testigos': {
        'Ee': {'silencio': 'abbr.', 'lectura': ''},
        'Ce': {'lectura': 'imehi kho bhikkhave catūhi', 'completa': True, 'parcial': True,
                'extension': {'words': 13, 'from': 'an-4-5:492', 'to': 'an-4-5:492'}}}}
    for mark in (True, False):
        xml = col.entry_note(3, note, 'Eᵉ inserts …pe…', {}, mark=mark, tras='bhāsati')
        rdg, = re.findall(r'<rdg wit="Ce"[^>]*/>', xml)
        assert 'full="partial" full-words="13" full-from="an-4-5:492" full-to="an-4-5:492"' in rdg
    note['testigos']['Ce'] = {'lectura': 'imehi ca'}
    assert 'full' not in col.entry_note(3, note, 'Eᵉ inserts …pe…', {}, mark=True, tras='bhāsati')


def test_the_dhammapada_cites_the_page_of_the_text_collated():
    """The VRI marks the edition of 1914 (p. 58) and the text is that of 1995 (p. 114)."""
    import foureditions.apparatus.collated as c
    note = {'testigos': {'Ee': {'lectura': 'nādiyate'}}, 'paginas': {'Ee': 'Dhp 114'}}
    pages = {'V': '0.0064', 'P': '0.0058'}
    assert ' Ee="0.114"' in c.referencia(note, pages, nikaya='Dhp')
    assert ' Ee="0.58"' in c.referencia(note, pages, nikaya='Ud')


@pytest.mark.parametrize('unit, last', [('Dhp 235-255', 72), ('Dhp 334-359', 101), ('Dhp 383-423', 118)])
def test_the_window_of_a_vagga_of_the_dhammapada_reaches_its_last_verse(unit, last):
    from foureditions.alignment import collate as co
    units, sheets = co._units(), {}
    co.texts(units, co.locate(units, unit), sheets=sheets)
    assert sheets['pts'][-1][0] == f'Dhp {last}'


def test_a_label_in_brackets_of_the_yamaka_is_a_heading():
    import foureditions.apparatus.collated as c
    raw = '<p rend="bodytext">tassa ghānāyatanaṃ nuppajjatīti? Āmantā. (Ghānāyatanamūlakaṃ)</p>'
    label = raw.index('Ghānāyatanamūlakaṃ')
    assert c._in_title(raw, label) and c._in_title(raw, label + len('Ghānāyatanamūlakaṃ'))
    assert not c._in_title(raw, raw.index('Āmantā') + len('Āmantā'))
    assert not c._in_title(raw, raw.index('</p>'))
    for other in ('(Mūlakaṃ saṃkhittaṃ)', '(Kusalamūlakaṃ.)', 'ekekapadamūlakaṃ cakkaṃ'):
        raw = f'<p rend="bodytext">Āmantā. {other}</p>'
        assert not c._in_title(raw, raw.index('ūlakaṃ') + len('ūlakaṃ'))
