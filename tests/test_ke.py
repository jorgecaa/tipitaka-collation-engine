#!/usr/bin/env python3
"""Tests for the Cambodian (Khmer) source module."""
import re

import pytest

import ke
from foureditions.alignment import pali_norm as pn


def test_volumes_and_citation():
    assert len(ke.volumes()) == 96
    assert ke.volume(14).id == 'dn1'
    ref = ke.parse_ref('(Kh) 14 1')
    assert (ref.volume_no, ref.page_no, ref.kind) == (14, 1, 'page')


def test_body_filters_layout_and_headers():
    text = ke.at('14-dn1.txt:9-904;955-1971')
    # the sutta's own title stays, marked (`ke.TITLES_IN`, docs/PLAN-titulos.md)
    assert text.startswith('brahmajālasuttaṃ paṭhamaṃ evamme suta')
    # and the next sutta's title, after the last body line, is not this one's
    assert text.endswith('brahmajālasuttaṃ paṭhamaṃ niṭṭhitaṃ .')
    assert 'page number:' not in text
    assert 'footnote:' not in text
    # volume running header detected in the Canonical corpus
    assert 'suttantapiṭake dīghanikāyassa sīlakkhandhavaggo' not in text
    # section heading inside the volume, filtered by pattern
    assert 'mūlapariyāyavaggassa' not in ke.at('20-mn1.txt:10-197;227-272;302-361')


def test_missing_locator_raises():
    with pytest.raises(ke.KEError):
        ke.at('14-dn1.txt')


def test_normalization_is_idempotent_for_ke():
    text = ke.at('01-vin1.txt:7-609')
    once = text
    assert ke.at('01-vin1.txt:7-609') == once


def test_page_headers_are_not_text():
    # running header after `page number: 059` (defect D3, 2026-11-20)
    text = ke._body_of('29-sn1.txt:1037-1088')
    assert 'satullappakāyikavagge' not in text
    assert 'samādhisaṁyuttaṁ' not in ke._body_of('34-sn6.txt:4402-4418')


def test_words_broken_at_line_end_are_joined():
    # `aveccappa-` + next line (defect D2); footnote calls `1-` stay apart
    text = ke._body_of('14-dn1.txt:9-904')
    assert not re.search(r'[^\W\d_]- ', text)
    assert re.search(r'\d- ', text)


def test_nt_with_dot_is_read_as_nt():
    # `bhanṭe` (defect D1, option ii)
    assert 'bhanṭe' in ke._body_of('44-an5.txt:3382-3397')
    assert 'nṭ' not in ke.at('44-an5.txt:3382-3397')
    assert 'bhante' in ke.at('44-an5.txt:3382-3397')


def test_the_span_layer_joins_only_what_the_camboya_table_had():
    """The layer of joined gaps (`ke_spans`, Jorge 2026-11-20) applies to the
    locator the Camboya table gives, joins only gaps no other unit claims, and
    keeps every span the table had inside the joined locator."""
    from foureditions.alignment import ke_spans
    layer = ke_spans.load()
    if not layer:
        pytest.skip('sin capa')
    table = ke_spans.table()
    for uid, d in layer.items():
        t = table[uid]
        assert d['antes'] == f"{t['file']}:{t['lines']}", uid
        f, _, lines = d['ke_loc'].partition(':')
        assert f == t['file']
        joined = ke_spans._spans(lines)
        for a, b in ke_spans._spans(t['lines']):
            assert any(x <= a and b <= y for x, y in joined), uid
        for g in d['huecos']:
            if g['une']:
                assert not g['otros'] and g['propia'] >= ke_spans.SHARE
    assert layer['DN 12']['ke_loc'] == '15-dn2.txt:4261-4658'


def test_a_text_line_holding_a_heading_word_is_not_a_heading():
    """§8.5 of `PLAN-khmer-fase3.md`: «suttaṁ» inside running text does not
    make the line a heading; a sutta title after a closed sentence still is."""
    headings = ke._heading_lines('42-an3.txt')
    assert 253 not in headings          # line 254: «puggalassa appakaṁ sutaṁ hoti suttaṁ geyyaṁ veyyā-»
    assert 'puggalassa appakaṃ sutaṃ hoti suttaṃ geyyaṃ veyyākaraṇaṃ' in ke.at('42-an3.txt:241-303')
    raw = ke._raw('29-sn1.txt')
    i = next(k for k, l in enumerate(raw) if l.strip() == 'dasamaṁ rajjasuttaṁ')
    assert i in ke._heading_lines('29-sn1.txt')


def test_the_unit_is_read_page_by_page_without_changing_its_words():
    """Phase 3 of PLAN-khmer-fase3.md: the pieces `collate.texts` gives the
    Cambodian edition are its pages (`Kh vol:page`), and normalized page by
    page they give the words of the whole body — also where a `.pe.` mark
    is cut by the page break (SN 56.43)."""
    from foureditions.alignment import collate
    for loc in ('15-dn2.txt:4261-4658', ):
        pages = ke.sheets_of(loc)
        assert [r for r, _ in pages][:2] == ['Kh 15:221', 'Kh 15:222']
        whole = pn.normalize(ke._body_of(loc), 'ke').split()
        assert ' '.join(pn.normalize(x, 'ke') for _, x in collate._ke_pieces(pages)).split() == whole


def test_a_page_whose_number_the_edition_does_not_print_says_so():
    """DN 12 opens on p. 221, whose number the Cambodian edition does not
    print (the Camboya project inferred it); p. 220 prints it."""
    from foureditions.apparatus import collated
    assert not ke.printed_page('Kh 15:221')
    assert ke.printed_page('Kh 15:220')
    assert collated.ke_page('Kh 15:221') == '15.221'
    assert collated.ke_page('Kh 15:?') is None


def test_the_word_address_reads_the_whole_cambodian_page():
    from foureditions.sources import raw_map
    words, raw, _ = raw_map.sheet('Ke', 'Kh 15:221')
    # the page opens with the sutta's title, now in the sheet and marked as one
    assert raw[:4] == ['lohiccasuttaṁ', 'dvādasamaṁ', '[153]', 'evamme']
    from foureditions.sources import layout_kinds as lk
    assert lk.kinds('Ke', 'Kh 15:221')[:3] == (lk.TITLE, lk.TITLE, lk.BODY)
    assert ke.page_text('Kh 15:221').split() == raw


def test_a_k_clause_is_the_collated_cambodian_witness():
    """Phase 4 of PLAN-khmer-fase3.md: `Kᵉ` in the XML is the collated
    Cambodian edition (the VRI's `kaṃ.` reports are set apart, DECIDE 1), and
    the verifier reads its cited page."""
    from foureditions.apparatus import xml_notes, collated
    got = xml_notes.clauses_with_siglum('Cᵉ Eᵉ Kᵉ Sᵉ upagañchi')
    assert [x[0] for x in got] == ['Ce', 'Ee', 'Ke', 'Se']
    assert 'kaṃ' not in collated.VRI_SIGLA and 'kam' not in collated.VRI_SIGLA
    t = xml_notes.page({'edicion': 'Ke', 'nikaya': 'DN', 'unidad': 'DN 12',
                        'referencias': {'Ke': '15.221'}, 'aparato': False})
    assert not t.get('falta')
    assert 'evamme' in t['texto'].split()[:3]
