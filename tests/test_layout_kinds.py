"""Titles and colophons of each witness's sheet (docs/PLAN-titulos.md, phase 2a)."""
from foureditions.sources import layout_kinds as lk, raw_map


def _marked(sig, ref):
    words = raw_map.sheet(sig, ref)[0]
    return [(w, k) for w, k in zip(words, lk.kinds(sig, ref)) if k != lk.BODY]


def test_a_line_that_closes_a_text_is_a_colophon():
    assert lk.is_colophon('Mahādukkhakkhandhasuttaṃ tatiyaṃ.')
    assert lk.is_colophon('mahādukkhakkhandhasuttaṁ niṭṭhitaṁ tatiyaṁ.')
    assert lk.is_colophon('Ekapuṇḍarīkattherassa apadānaṃ samattaṃ.')
    assert lk.is_colophon('taṇhāvaggo catuvīsatimo.')
    assert not lk.is_colophon('1. 2. 4.')
    assert not lk.is_colophon('Cūḷadukkhakkhandhasuttaṃ')
    assert not lk.is_colophon('akusalā dhammā na uppajjittha suddhāvāsānaṃ dutiye')


def test_mn_13_and_14_in_the_bjt():
    # the page of the MN 13/14 border: MN 13's colophon and MN 14's title, which the
    # body-only page left out
    assert _marked('Ce', 'mn-1-2:214') == [('mahādukkhakkhandhasuttaṃ', lk.COLOPHON),
                                           ('tatiyaṃ.', lk.COLOPHON),
                                           ('cūḷadukkhakkhandhasuttaṃ', lk.TITLE)]


def test_mn_13_and_14_in_the_khmer():
    assert _marked('Ke', 'Kh 20:334')[0] == ('mahādukkhakkhandhasuttaṃ', lk.COLOPHON)
    # at the top of its page, MN 14's title is no longer taken for the running head
    assert _marked('Ke', 'Kh 20:335') == [('catutthaṃ', lk.TITLE),
                                          ('cūḷadukkhakkhandhasuttaṃ', lk.TITLE)]


def test_mn_13_and_14_in_the_thai():
    assert [k for _, k in _marked('Se', '12:178')] == [lk.COLOPHON] * 3
    assert _marked('Se', '12:179') == [('cūḷadukkhakkhandhasuttaṃ', lk.TITLE)]


def test_the_pts_closes_mn_13_with_its_colophon_and_opens_mn_14_with_a_number():
    assert _marked('Ee', 'MN I 90') == [('mahādukkhakkhandhasuttaṃ.', lk.COLOPHON),
                                        ('tatiyaṃ.', lk.COLOPHON)]
    assert _marked('Ee', 'MN I 91') == []


def test_feer_s_samyutta_titles_its_suttas_in_its_own_form():
    assert ('nimokkho.', lk.TITLE) in _marked('Ee', 'SN I 2')


def test_the_mahasangiti_marks_its_headings_and_closings():
    assert lk.kinds('Ms', 'mn13:38.5') == (lk.COLOPHON,) * 3


def test_a_reading_s_kind_is_that_of_its_words():
    assert lk.reading_kind('Ce', ('mn-1-2:214', 1), ('mn-1-2:214', 3)) == lk.BODY
    n = len(raw_map.sheet('Ce', 'mn-1-2:214')[0])
    words = raw_map.sheet('Ce', 'mn-1-2:214')[0]
    k = words.index('cūḷadukkhakkhandhasuttaṃ') + 1
    assert lk.reading_kind('Ce', ('mn-1-2:214', k), ('mn-1-2:214', k)) == lk.TITLE
    assert lk.reading_kind('Ce', ('mn-1-2:214', k), ('mn-1-2:214', min(n, k + 3))) == 'mixed'


def test_the_mahasangiti_s_sutta_title_is_collated_as_a_title():
    from foureditions.sources import ms
    assert ms.segments('mn14', con_rotulos=True)[0] == ('mn14:0.2', 'Cūḷadukkhakkhandhasutta')
    # the body alone still has no header
    assert ms.segments('mn14')[0][0] == 'mn14:1.1'
    assert lk.kinds('Ms', 'mn14:0.2') == (lk.TITLE,)


# ── phase 2c: a claim on a VRI title or colophon by the kind of its words ──────────────────
def _at(word: int) -> dict:
    return {'direcciones': {'Ce': {'start': ['mn-1-2:214', word], 'end': ['mn-1-2:214', word]}}}


def _title_word() -> int:
    return raw_map.sheet('Ce', 'mn-1-2:214')[0].index('cūḷadukkhakkhandhasuttaṃ') + 1


def test_on_a_vri_title_body_text_is_set_aside_and_a_title_enters():
    from foureditions.apparatus import collated as cd
    body = cd.title_claim(_at(1), 'Ce', {'lectura': 'x'}, 'MN', 'cūḷadukkhakkhandhasuttaṃ')
    assert body == f'{cd.TITULO}: cuerpo de texto'
    assert cd.title_claim(_at(_title_word()), 'Ce', {'lectura': 'x'}, 'MN') is None


def test_an_omission_of_a_title_enters_save_where_the_edition_prints_none():
    from foureditions.apparatus import collated as cd
    om = {'silencio': 'om.'}
    assert cd.title_claim({}, 'Ee', om, 'MN') == f'{cd.TITULO}: {cd.NO_TITLE_PRINTED}'
    assert cd.title_claim({}, 'Ee', om, 'SN') is None
    assert cd.title_claim({}, 'Ce', om, 'MN') is None
    assert cd.title_claim({}, 'Ee', {'silencio': 'abbr.'}, 'MN') is None


def test_on_a_vri_colophon_only_a_title_or_body_text_of_the_edition_is_set_aside():
    from foureditions.apparatus import collated as cd
    # MN 13 «niṭṭhitaṃ» against «Cᵉ cūḷadukkhakkhandhasuttaṃ», the next sutta's title
    assert cd.title_claim(_at(_title_word()), 'Ce', {'lectura': 'x'}, 'MN', site='colophon') \
        == f'{cd.TITULO}: {cd.TITLE_ON_COLOPHON}'
    assert cd.title_claim(_at(1), 'Ce', {'lectura': 'x'}, 'MN', site='colophon') \
        == f'{cd.TITULO}: cuerpo de texto'
    colophon = raw_map.sheet('Ce', 'mn-1-2:214')[0].index('mahādukkhakkhandhasuttaṃ') + 1
    assert lk.reading_kind('Ce', ('mn-1-2:214', colophon), ('mn-1-2:214', colophon)) \
        == lk.COLOPHON
    assert cd.title_claim(_at(colophon), 'Ce', {'lectura': 'x'}, 'MN', site='colophon') is None
    assert cd.title_claim({}, 'Ce', {'silencio': 'om.'}, 'MN', site='colophon') is None
    assert cd.title_claim({}, 'Ce', {'lectura': 'x'}, 'MN', site='colophon') is None


def test_what_the_layout_sets_aside_on_a_title_is_not_published():
    from foureditions.apparatus import collated as cd, unknown as un
    assert un.cause_of(f'{cd.TITULO}: cuerpo de texto', 'lectura') == 'no-heading'
    assert un.cause_of(f'{cd.TITULO}: colofón', 'lectura') == 'no-heading'
    assert un.cause_of(f'{cd.TITULO}: {cd.TITLE_ON_COLOPHON}', 'lectura') == 'no-heading'
    assert un.cause_of(f'{cd.TITULO}: {cd.NO_TITLE_PRINTED}', 'silencio') == 'no-title-printed'
    assert un.unreliable_of('Ce', 'no-heading', {}, 'evaṃ me sutaṃ') is None
    assert un.unreliable_of('Ee', 'no-title-printed', {}, '') is None
    # a title the edition has, set aside on the old rule, keeps its cause
    assert un.cause_of(cd.TITULO, 'silencio') == 'absent-heading'
    assert 'no-title-printed' in un.CAUSES and 'no-title-printed' in un.MEANS


def test_a_title_the_bjt_prints_after_its_text_is_a_colophon():
    # Jātaka: stanza, then «1. Apaṇṇakajātakaṃ.»; tipitaka.lk's tree points at the stanza
    w, k = lk.bjt_sheet('kn-jat', 2, True)
    marked = dict(zip(w, k))
    assert marked['Apaṇṇakajātakaṃ.'] == lk.COLOPHON
    assert marked['Vaṇṇupathajātakaṃ.'] == lk.COLOPHON
    assert marked['Apaṇṇakavaggo'] == lk.TITLE
    # Dhs: «Hetugocchakaṃ.» after its mātikā
    w, k = lk.bjt_sheet('ap-dhs', 6, True)
    assert dict(zip(w, k))['Hetugocchakaṃ.'] == lk.COLOPHON
    # MN: the title before its text stays a title
    w, k = lk.bjt_sheet('mn-1-2', 214, True)
    assert dict(zip(w, k))['Cūḷadukkhakkhandhasuttaṃ'] == lk.TITLE


def test_a_rule_heading_of_the_pts_suttavibhanga_is_a_title():
    """«PĀCITTIYA, VIII.» (Vin IV 265, centred) and « PĀCITTIYA, IX.» (Vin IV 266, flush): the
    comma had made them verse lines."""
    from foureditions.sources.layout_kinds import TITLE, pts_line_kinds
    got = dict(pts_line_kinds('Vin IV', ['                          PĀCITTIYA, VIII.',
                                         ' PĀCITTIYA, IX.', 'vā chaḍḍāpeyya vā, pācittiyan ti. ║1║']))
    assert got['                          PĀCITTIYA, VIII.'] == TITLE
    assert got[' PĀCITTIYA, IX.'] == TITLE
    assert got['vā chaḍḍāpeyya vā, pācittiyan ti. ║1║'] != TITLE


def test_a_claim_that_differs_only_in_headings_is_not_a_variant(monkeypatch):
    """`HEADINGS_NOT_VARIANTS` (Jorge, 2026-12-22): the headings of both sides taken away, what is
    left reads the same."""
    from foureditions.apparatus import collated as cd, unknown as un
    laid = {'Ee': [], 'Ce': []}
    monkeypatch.setattr(cd, '_heading_words', lambda note, s, words: laid[s][:len(words)])
    # «kāṇamātusikkhāpadaṃ» against the PTS's «pācittiya», a title
    laid['Ee'] = [True]
    assert cd.heading_need({}, 'Ee', 'pācittiya', 'kāṇamātusikkhāpadaṃ') == (1, 1)
    # the same word as text of the edition's is a reading
    laid['Ee'] = [False]
    assert cd.heading_need({}, 'Ee', 'pācittiya', 'kāṇamātusikkhāpadaṃ') is None
    # an omission needs the whole lemma to be a heading
    assert cd.heading_need({}, 'Ee', '', 'vihārasuttaṃ evaṃ') == (2, 2)
    # a title before the same text, and before another text
    laid['Ce'] = [True, False, False]
    assert cd.heading_need({}, 'Ce', 'x evaṃ me', 'vihārasuttaṃ evaṃ me') == (1, 3)
    assert cd.heading_need({}, 'Ce', 'x evaṃ te', 'vihārasuttaṃ evaṃ me') is None
    # the lemma's words outside those must all be headings of the VRI's
    needs = {'Ee': (1, 1), 'Ce': (1, 3)}
    assert cd.heading_claims(needs, [True, False, False]) == ['Ce']
    assert cd.heading_claims(needs, [False, False, False]) == []
    assert cd.heading_claims({'Ee': (1, 1)}, [True]) == ['Ee']
    # what it sets aside keeps the form the edition prints
    reason = f'{cd.TITULO}: {cd.HEADING_ONLY}'
    assert un.cause_of(reason, 'lectura') == 'heading' and 'heading' in un.FORM_CAUSES
    assert un.cause_of(reason, 'silencio') == 'absent-heading'


def test_a_title_whose_place_is_not_known_is_known_by_its_words():
    from foureditions.apparatus import collated as cd
    # Tha-ap 483, Sᵉ; Ja 59, Kᵉ; Tha-ap 63, Sᵉ: no address for the reading
    assert cd.heading_need({}, 'Se', 'paṃsukūlasaññakattherassāpadānaṃ samattaṃ',
                           'paṃsukūlasaññakattherassāpadānaṃ paṭhamaṃ') == (2, 2)
    assert cd.heading_need({}, 'Ke', 'bherivādajātakaṃ navamaṃ', 'bherivādakajātakaṃ navamaṃ') == (2, 2)
    assert cd.heading_need({}, 'Se', 'gāthāyo abhāsitthāti sakacittaniyattherassa apadānaṃ samattaṃ',
                           'gāthāyo abhāsitthāti sakacintaniyattherassāpadānaṃ paṭhamaṃ') == (0, 2)
    # a spelling of the text's beside a title is not a difference of titles (SN 48.2, Snp 2.2)
    assert cd.heading_need({}, 'Se', 'sambodhiparāyanoti dutiyaṃ', 'sambodhiparāyaṇoti dutiyaṃ') is None
    # text of the edition's is not one
    assert cd.heading_need({}, 'Se', 'dukkhaṃ', 'aniccaṃ') is None
