"""The Paṭṭhāna's own collation, cell by cell (docs/PLAN-patthana.md, phase 3)."""
import collections
import json
import os

import pytest

from foureditions.alignment import patthana_align as pa
from foureditions.research.precision import measure_patthana_align as measure
from foureditions.research.precision import measure_patthana_bench as bench
from foureditions.research.precision.measure_pts_start import OUT_DIR


def notes(base, other, edition='bjt', **more):
    """`[(words of the base, reading or silence)]`."""
    b = pa.prepare(base.split(), 'vri').text
    return [(' '.join(b[n.first:n.end]), n.reading or n.silence)
            for n in pa.collate(base.split(), other.split(), edition, pa._engine().SIGLUM[edition], **more).notes]


CLAUSE = 'kusalo dhammo kusalassa dhammassa {}paccayena paccayo. '


# ─────────────────────────────────────────────── abbreviations
@pytest.mark.parametrize('printed', ['hetu…pe….', 'hetu -…pe…-', 'hetupacca…pe….', 'hetupacca,', 'hetu,', 'hetu°'])
def test_a_condition_cut_short_is_an_abbreviation(printed):
    got = notes(CLAUSE.format('hetu') + 'tīṇi', f'kusalo dhammo kusalassa dhammassa {printed} tīṇi')
    assert got == [('hetupaccayena paccayo', 'abbr.')]


def test_a_cut_word_is_never_a_reading():
    """Decision D1, also where it is not of the base's word."""
    for printed in ('ārammaṇa…pe….', 'vipāka,', 'upanissayapacca,'):
        got = notes(CLAUSE.format('hetu') + 'tīṇi', f'kusalo dhammo kusalassa dhammassa {printed} tīṇi')
        assert got == [('hetupaccayena paccayo', 'abbr.')], printed


def test_a_whole_word_before_a_mark_is_a_reading():
    assert notes('sahajātā nānākkhaṇikā tīṇi', 'sahajātā nānākhaṇikā…pe…. tīṇi') == [('nānākkhaṇikā', 'nānākhaṇikā')]


def test_the_dhammassa_left_out_before_a_cut_condition():
    got = notes('arūpī dhammo arūpissa dhammassa kammapaccayena paccayo sahajātā', 'arūpī dhammo arūpissa kamma…pe…. sahajātā')
    assert got == [('dhammassa kammapaccayena paccayo', 'abbr.')]


def test_a_bare_condition_with_a_stop_is_cut_only_in_the_sinhalese():
    assert pa.prepare(['atthi,'], 'bjt').cut and not pa.prepare(['atthi,'], 'se').cut


def test_the_denial_before_a_mark_is_the_beginning_of_its_word():
    got = notes('nevadassanena nabhāvanāya pahātabbahetuko dhammo uppajjati',
                'nevadassanena na -…pe…- hetuko dhammo uppajjati')
    assert got == [('nabhāvanāya pahātabbahetuko', 'abbr.')]


def test_what_stands_where_the_edition_has_its_mark_is_not_omitted():
    base = 'ekaṃ khandhaṃ paṭicca tayo khandhā paṭisandhikkhaṇe vatthuṃ kaṭattārūpaṃ kusalaṃ dhammaṃ paṭicca'
    assert notes(base, 'ekaṃ khandhaṃ paṭicca tayo khandhā …pe… kusalaṃ dhammaṃ paṭicca', 'se') == [
        ('paṭisandhikkhaṇe vatthuṃ kaṭattārūpaṃ', 'abbr.')]
    assert notes(base, 'ekaṃ khandhaṃ paṭicca tayo khandhā kusalaṃ dhammaṃ paṭicca', 'se') == [
        ('paṭisandhikkhaṇe vatthuṃ kaṭattārūpaṃ', 'om.')]


def test_the_mark_without_its_dots():
    assert pa.prepare(['cha.pe.', 'nakamme'], 'se')[:3] == (('cha', 'nakamme'), (0, 1), frozenset({1}))
    assert pa.prepare(['pe'], 'vri').text == ('pe',)        # the base's own word keeps its number


def test_text_both_print_beside_a_mark_of_each_is_not_skipped():
    """Two texts that abbreviate together: neither what follows is an abbreviation of the edition, nor
    is it a passage in full."""
    tail = 'nadassanena pahātabbo dhammo uppajjati vatthuṃ paccayā moho tīṇi'
    got = pa.collate(f'tayo khandhā…pe… {tail}'.split(), f'tayo khandhā…pe… {tail.replace("moho", "rāgo")}'.split(),
                     'se', 'Se').notes
    assert [(n.reading, n.complete) for n in got] == [('rāgo', False)]


# ─────────────────────────────────────────────── what the edition says elsewhere, or not at all
def test_a_referral_says_nothing_of_what_it_refers_to():
    got = notes('kusalaṃ dhammaṃ paccayā kusalo dhammo uppajjati nahetupaccayā akusale khandhe paccayā moho hetuyā tīṇi',
                'kusalaṃ dhammaṃ paccayā kusalo dhammo uppajjati evaṃ vitthāretabbaṃ hetuyā tīṇi', 'ms')
    assert 'om.' not in [r for _, r in got]


def test_an_estimated_end_gives_no_omission():
    base, short = 'hetuyā tīṇi ārammaṇe dve adhipatiyā nava', 'hetuyā tīṇi ārammaṇe dve'
    assert notes(base, short, 'se') == [('adhipatiyā nava', 'om.')]
    assert notes(base, short, 'se', ends=(True, False)) == []


def test_the_passage_in_full():
    base, other = 'dve khandhe…pe… hetuyā tīṇi', 'dve khandhe paṭicca dve khandhā hetuyā tīṇi'
    note, = pa.collate(base.split(), other.split(), 'se', 'Se').notes
    assert (note.reading, note.complete) == ('khandhe paṭicca dve khandhā', True)
    note, = pa.collate(base.split(), 'dve khandhe (saṅkhittaṃ.) hetuyā tīṇi'.split(), 'se', 'Se').notes
    assert not note.complete             # it abbreviates too


# ─────────────────────────────────────────────── readings
@pytest.mark.parametrize('other', ['na hetudhammo uppajjati', 'nahetu dhammo uppajjati', 'na hetu dhammo uppajjati'])
def test_division_is_no_variant(other):
    assert notes('nahetu dhammo uppajjati', other) == []


def test_a_compound_printed_apart_is_one_place():
    base = 'dhammaṃ paṭicca nevācayagāmināpacayagāmī dhammo'
    assert notes(base, 'dhammaṃ paṭicca neva ācayagāmi na apacayagāmī dhammo') == [
        ('nevācayagāmināpacayagāmī', 'neva ācayagāmi na apacayagāmī')]


def test_a_phrase_for_a_compound_is_a_variant():
    assert notes('kusalo upādārūpaṃ paṭicca', 'kusalo upādāya rūpaṃ paṭicca') == [('upādārūpaṃ', 'upādāya rūpaṃ')]


def test_an_added_denial_goes_with_the_word_it_denies():
    assert notes('dhammaṃ paṭicca kāmāvacaro dhammo', 'dhammaṃ paṭicca na kāmāvacaro dhammo') == [
        ('kāmāvacaro', 'na kāmāvacaro')]


def test_one_word_for_another_beside_the_mark_of_the_base():
    assert notes('pubbe suciṇṇāni assādeti…pe… jhānā vuṭṭhahitvā', 'pubbe suciṇṇāni paccavekkhati jhānā vuṭṭhahitvā') \
        == [('assādeti', 'paccavekkhati')]


# ─────────────────────────────────────────────── order (decision D7)
def test_exchanged_conditions_are_two_variants():
    base = CLAUSE.format('hetu') + 'akusalo ' + CLAUSE.format('ārammaṇa')
    other = CLAUSE.format('ārammaṇa') + 'akusalo ' + CLAUSE.format('hetu')
    assert notes(base, other, 'se') == [('hetupaccayena', 'ārammaṇapaccayena'), ('ārammaṇapaccayena', 'hetupaccayena')]


def test_a_list_in_another_order_is_a_change_of_order():
    got = pa.collate('sampayuttake ca khandhe paccayā moho'.split(), 'sampayuttake khandhe ca paccayā moho'.split(), 'se', 'Se')
    assert [(n.first, n.end, n.reading) for n in got.notes] == [(1, 3, 'khandhe ca')] and got.counts['cambio de orden'] == 2


def test_an_abbreviation_inside_a_change_of_order_leaves_it_untold():
    assert ('ca khandhe', 'khandhe ca') not in notes('sampayuttake ca khandhe paccayā moho', 'sampayuttake khandhe …pe… ca paccayā moho')


# ─────────────────────────────────────────────── what no note told (2026-12-27)
def test_one_compound_for_several_words_is_one_reading():
    base = 'purimā purimā domanassasahagatā vicikicchāsahagatā uddhaccasahagatā khandhā pacchimassa'
    assert notes(base, 'purimā purimā domanassavicikicchāuddhaccasahagatā khandhā pacchimassa', 'pts') == [
        ('domanassasahagatā vicikicchāsahagatā uddhaccasahagatā', 'domanassavicikicchāuddhaccasahagatā')]


def test_a_reading_goes_with_the_missing_words_it_is_like():
    base = 'ekaṃ savipākaṃ nissayamūlakaṃ upanissayasabhāgaṃ natthiyā satta'
    assert notes(base, 'ekaṃ upanissayamūlakaṃ natthiyā satta', 'se') == [
        ('savipākaṃ nissayamūlakaṃ upanissayasabhāgaṃ', 'upanissayamūlakaṃ')]


def test_a_word_that_lost_its_dot_is_an_abbreviation():
    base = 'ārammaṇapurejātaṃ vatthuṃ aniccato ārammaṇapurejātaṃ cakkhuṃ aniccato'
    assert ('ārammaṇapurejātaṃ', 'ārammaṇapure') not in notes(base, 'ārammaṇapure…pe… vatthuṃ aniccato ārammaṇapure cakkhuṃ aniccato')


def test_a_word_joined_with_the_next_is_not_missing():
    base = 'paccayo kusalo hetu dhammo kusalassa hetussa dhammassa'
    assert notes(base, 'paccayo kusalo hetudhammo kusalassa hetussa dhammassa') == []


def test_what_is_missing_of_two_alike_is_the_one_that_is_not_there():
    """`naadhipatiyā nava` is missing: `nanissaye` is not a reading of `naadhipatiyā`."""
    (lemma, said), = notes('naanantare nava naadhipatiyā nava nanissaye nava naupanissaye dve', 'naanantare nava nanissaye nava naupanissaye dve', 'se')
    assert sorted(lemma.split()) == ['naadhipatiyā', 'nava'] and said == 'om.'       # with either `nava`


def test_two_endings_exchanged_are_two_readings():
    assert notes('paccayā dve khandhā dve khandhe ca', 'paccayā dve khandhe dve khandhā ca', 'se') == [
        ('khandhā', 'khandhe'), ('khandhe', 'khandhā')]


# ─────────────────────────────────────────────── the bench and the unit
@pytest.fixture(scope='module')
def judged():
    book = next(b for b in bench.books('abierto') if b['unit'] == 'Paṭṭh V.2')
    return bench.summarise(sum((measure.on_bench((book, s))[0] for s in bench.EDITIONS), collections.Counter()))


@pytest.mark.parametrize('siglum', list(bench.EDITIONS))
def test_the_bench_is_not_worse_than_the_engine(judged, siglum):
    """On one open unit, against the engine's figures on the whole open part."""
    now = judged[siglum]
    with open(os.path.join(OUT_DIR, 'patthana_banco_hoy.json'), encoding='utf-8') as fh:
        engine = json.load(fh)['editions'][siglum]
    assert now['told, %'] >= max(97, engine['told, %']) and now['false notes, %'] <= min(1, engine['false notes, %'])


def test_the_exchanges_planted_are_found():
    book = next(b for b in bench.books('abierto') if b['unit'] == 'Paṭṭh VI.11')
    words, changes = book['base'].split(), book['changes']['Ce']
    got = pa.collate(words, bench.printed(words, changes).split(), 'bjt', 'Ce')
    of = pa.OfEdition([pa._engine().Variant(n.end, ' '.join(words[n.first:n.end]), {'Ce': n.reading})
                       for n in got.notes], {}, {}, {}, {}, {})
    planted = sorted(c['a'] for c in changes if c['t'] == 'movida')
    assert [x[0] for x in measure.exchanges(of, words, 'Ce')] == planted[::2]


def test_a_unit_has_the_form_of_the_engine():
    from foureditions.alignment import patthana_windows as pw
    from foureditions.rendering import tex
    unit = 'Paṭṭh V.3'
    found = pa.variantes(unit)
    base = [x for s in pw.sections(unit) for x in pa.prepare(pw.text_of(s, 'vri').split(), 'vri').text]
    assert found and all(base[v.position - len(v.base.split()):v.position] == v.base.split() for v in found)
    for v in found:
        assert 'Ee' not in v.readings and not set(v.concord) & set(v.readings)
        assert set(v.concord) | set(v.quiet or ()) >= {'Se', 'Ce', 'Ms'} - set(v.readings)
    text = {'vri': ' '.join(pw.text_of(s, 'vri') for s in pw.sections(unit))}
    kept, _ = tex.prune(list(found), text['vri'], text)
    assert kept


def test_what_an_edition_abridges_in_a_joined_lemma_is_no_reading():
    """`domanassasahagatā, vicikicchā…pe…` beside another edition's reading of both words is an abbreviation."""
    co, base = pa._engine(), 'domanassasahagatā vicikicchāsahagatā khandhā'.split()
    def joined(ce, quiet):
        v = co.Variant(2, ' '.join(base[:2]), {'Ee': 'domanassavicikicchāsahagatā', 'Ce': ce})
        return pa._abbreviated_still([v], base, quiet, {})[0]
    v = joined('domanassasahagatā', {2: {'Ce': 'abbr.'}})
    assert v.readings == {'Ee': 'domanassavicikicchāsahagatā', 'Ce': ''} and v.abbreviate == ('Ce',)
    assert joined('domanassasahagatā', {}).readings['Ce'] == 'domanassasahagatā'          # it lacks the other word
    assert joined('domanassagatā', {2: {'Ce': 'abbr.'}}).readings['Ce'] == 'domanassagatā'    # another word
