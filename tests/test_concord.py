"""Witnesses that read as the base (`Variant.concord`; PLAN-concordancia-con-la-base.md, phase 1).

What counts as identical is Jorge's list (2026-11-24): word division, the
quotative `ti` written apart, `ṃy`/`ññ`, the niggahīta assimilated to a stop,
a word-final `m` for `ṃ`, and in the PTS a word-final `n` and `ṅ` before
`s`/`h`. Everything else is a difference.
"""
import pytest

from foureditions.alignment import collate as co


@pytest.mark.parametrize('witness, base, siglum', [
    ('carantī ti', 'carantīti', 'Ee'),             # quotative ti apart
    ('dibba vaṇṇaṃ', 'dibbavaṇṇaṃ', 'Se'),          # pure division
    ('sakaññeva', 'sakaṃyeva', 'Ce'),               # ññ / ṃy
    ('evannāmo', 'evaṃnāmo', 'Ce'),                 # assimilated nasal
    ('samphusanā', 'saṃphusanā', 'Se'),
    ('dukkhasamudayam', 'dukkhasamudayaṃ', 'Ee'),   # final m
    ('nagaran', 'nagaraṃ', 'Ee'),                   # PTS final n
    ('vīmaṅsī', 'vīmaṃsī', 'Ee'),                   # PTS ṅ before s
    # 2026-11-25: pure division asked first, whatever letter the piece ends in
    ('evam evaṃ', 'evamevaṃ', 'Ee'),                # a piece ending in m
    ('n atthi', 'natthi', 'Ee'),                    # the elided negative, printed `n' atthi`
    ('ken aṭṭhena', 'kenaṭṭhena', 'Ee'),
    ('dukkha samudayam', 'dukkhasamudayaṃ', 'Ee'),  # division and the final m together
    # 2026-11-25, Jorge: «evañhi = evaṃ hi»: the niggahīta before h
    ('evaṃ hi', 'evañhi', 'Ee'),
    ('atidhantaṃ hi', 'atidhantañhi', 'Ee'),
    ('imañhānanda', 'imaṃ hānanda', 'Ke'),          # and the other way round
])
def test_lo_que_jorge_cuenta_como_identico(witness, base, siglum):
    assert co.same_reading(witness, base, siglum)


@pytest.mark.parametrize('witness, base, siglum', [
    ('cha vassāni', 'chabbassāni', 'Ee'),           # junction with a change
    ('yenupaṭṭhānasālā', 'yena upaṭṭhānasālā', 'Se'),  # elision
    ('supaṭipanno', 'suppaṭipanno', 'Ce'),          # double / single
    ('sahavyataṃ', 'sahabyataṃ', 'Ce'),             # vya / bya
    ('evamassa', 'evaṃ assa', 'Se'),                # ṃ before a vowel, joined
    ('nagaran', 'nagaraṃ', 'Ce'),                   # final n: PTS only
    ('vīmaṅsī', 'vīmaṃsī', 'Se'),                   # ṅ before s: PTS only
    ('desissāmi', 'desessāmi', 'Se'),
    ('evaṃ hi', 'evanhi', 'Ee'),                    # n before h: not the niggahīta (2026-11-25)
    ('evaṃ evaṃ', 'evamevaṃ', 'Ee'),                # a change of nasal is not division
])
def test_lo_demas_no_concuerda(witness, base, siglum):
    assert not co.same_reading(witness, base, siglum)


def test_concord_pide_todas_las_palabras_del_lema_y_quita_las_lecturas():
    vs = [co.Variant(5, 'a b', {'Ee': 'x'}), co.Variant(7, 'c', {'Se': 'y'})]
    agree = {4: {'Ce', 'Se', 'Ee'}, 5: {'Ce', 'Ee'}, 7: {'Ce', 'Se'}}
    a, b = co._with_concord(vs, agree)
    assert a.concord == ('Ce',)          # Se lacks word 5; Ee has a reading
    assert b.concord == ('Ce',)          # Se has a reading here


# ───────────────────────── phase 3: the page of each concordant witness, and `concord` in the XML
def test_concord_lleva_la_pagina_del_testigo_tomada_de_la_ultima_palabra_del_lema():
    v = co.Variant(5, 'a b', {'Ee': 'x y'}, {}, ())
    agree = {4: {'Ce': 'mn-1:134', 'Se': None}, 5: {'Ce': 'mn-1:136', 'Se': None, 'Ee': 'MN I 5'}}
    (w,) = co._with_concord([v], agree)
    assert w.concord == ('Ce', 'Se')
    assert w.concord_page == {'Ce': 'mn-1:136'}       # Se has no traced page; Ee reads otherwise


def test_las_referencias_de_los_concordantes_son_las_de_un_testigo_citado():
    from foureditions.apparatus import collated as cl
    note = {'lema': 'sevitabbā', 'concuerda': ['Ee', 'Ms', 'Se'],
            'paginas_concuerda': {'Ms': 'sn56.11:1.1', 'Ee': 'SN V 421'}}
    refs = cl.concord_refs(note, {'P': '5.0421', 'T': '19.0526', 'V': '3.0123'}, 'SN')
    assert refs['Ee']['Ee'] == '5.421'                  # from the VRI's own P mark
    assert refs['Se']['Se'] == '19.526'                 # from the VRI's own T mark
    assert refs['Ms']['Ms'] == 'sn56.11:1.1'            # from the collation


def test_el_atributo_concord_va_tras_agree2_y_se_quita_sin_dejar_rastro():
    from foureditions.verification import concord as cc
    a = ' n="3" q="0.99" agree3="Ce" agree2="" Be="1.2"'
    b = cc.with_concord(a, 'Ee Se')
    assert b == ' n="3" q="0.99" agree3="Ce" agree2="" concord="Ee Se" Be="1.2"'
    assert cc.with_concord(b, 'Se') == ' n="3" q="0.99" agree3="Ce" agree2="" concord="Se" Be="1.2"'
    assert cc.with_concord(b, '') == a                  # no witness: no attribute
    assert cc.with_concord(' n="3"', 'Ce') == ' n="3" concord="Ce"'


def test_the_base_heads_concord_in_every_note():
    """Bᵉ reads its own lemma: it heads `concord` always, also where no witness was verified
    (Jorge, 2026-11-27: «deja Be, es importante que esté»)."""
    from foureditions.verification import concord as cc
    assert cc.concord_value([]) == 'Be'
    assert cc.concord_value(['Ce', 'Se']) == 'Be Ce Se'
    assert cc.concord_value(['Be', 'Ee']) == 'Be Ee'


# ───────────────────────── the order route judges the lemma only: its exceptions
def test_la_excepcion_de_orden_entra_sin_mirar_las_rutas_y_pide_su_sitio(monkeypatch):
    from foureditions.verification import concord as cc
    monkeypatch.setattr(cc, 'EXCEPTIONS',
                        {('s0000m', 'Ee'): [(7, 'kariya', 'kariyasukhāni', 'pegado al siguiente')]})
    p = {'archivo': 's0000m', 'edicion': 'Ee', '_wi': 7,
         '_W': ['x', 'sukhāni', 'c', 'd', 'e', 'f', 'kariya', 'sukhāni']}
    assert cc.excepcion(p) == 'pegado al siguiente'
    assert cc.verdict(p) == (True, 'excepción')
    assert cc.excepcion(dict(p, _wi=8)) == ''             # otra nota
    assert cc.excepcion(dict(p, edicion='Ce')) == ''      # otro testigo
    # la VRI cambió: la palabra del lema ya no está en su sitio
    assert cc.excepcion(dict(p, _W=['x', 'y', 'c', 'd', 'e', 'f', 'kāriya', 'sukhāni'])) == ''


def test_el_recuento_dice_la_excepcion_que_no_tuvo_afirmacion(monkeypatch):
    from foureditions.verification import concord as cc
    monkeypatch.setattr(cc, 'EXCEPTIONS', {('s0000m', 'Ee'): [(7, 'kariya', '', 'pegado'),
                                                              (9, 'kariya', '', 'pegado')]})
    monkeypatch.setattr(cc, 'population', lambda notes=None: [
        {'archivo': 's0000m', 'edicion': 'Ee', '_wi': 7,
         '_W': ['a', 'b', 'c', 'd', 'e', 'f', 'kariya']}])
    monkeypatch.setattr(cc, 'verdicts', lambda pop, cores=None: [cc.verdict(pop[0])])
    out = cc.run(write=False)
    assert out['entran'] == 1 and out['por testigo'] == {'Ee excepción': 1}
    assert out['excepciones sin uso'] == ['s0000m Ee 9']


@pytest.mark.lento
def test_el_cotejo_da_pagina_a_los_concordantes_que_se_leen_por_pagina():
    U = co._units()
    vs = co.aparato(U, co.locate(U, 'SN 56.11'))[1]
    con = [(t, (v.concord_page or {}).get(t)) for v in vs for t in v.concord]
    for sig in ('Ce', 'Ee', 'Ms', 'Ke'):
        pages = [p for t, p in con if t == sig]
        assert pages and all(pages), sig


@pytest.mark.lento
def test_en_una_fila_identica_larga_cada_palabra_lleva_su_propia_pagina():
    # SN 22.38: the Mahāsaṅgīti reads the whole unit as the base, one row of 420
    # words; every concordant note took the row's first segment (`sn22.38:1.1`)
    U = co._units()
    vs = co.aparato(U, co.locate(U, 'SN 22.38'))[1]
    pages = [(v.concord_page or {}).get('Ms') for v in vs if 'Ms' in v.concord]
    assert len(set(pages)) > 20 and pages.count('sn22.38:1.1') <= 1
