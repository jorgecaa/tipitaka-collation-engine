"""The PTS's Paṭṭhāna, prepared and collated (docs/PLAN-patthana.md, phase 4)."""
import functools

import pytest

from foureditions.alignment import collate as engine
from foureditions.alignment import patthana_align as pa
from foureditions.alignment import patthana_pts as pp
from foureditions.alignment import patthana_windows as pw
from foureditions.research.precision import measure_patthana_align as measure

PRINTED = ('Paṭṭh I.1', 'Paṭṭh I.2', 'Paṭṭh I.3', 'Paṭṭh III.1')


def notes(base, printed):
    """`[(words of the base, reading or silence)]` of a text as the PTS prints it."""
    b = pa.prepare(base.split(), 'vri').text
    return [(' '.join(b[n.first:n.end]), n.reading or n.silence)
            for n in pa.collate(base.split(), pp.ready(printed.split()), 'pts', 'Ee').notes]


def page(volume, n, first, last):
    """The words prepared of some lines of a page."""
    st = pw.stream('pts')
    lines = {tuple(map(int, p[0].rsplit(':', 2)[1:])): (p[3], st.end(k))
             for k, p in enumerate(st.pieces) if p[0].startswith(volume + ':')}
    own = [v for (m, i), v in lines.items() if m == n and first <= i <= last]
    return pp.text(min(a for a, _ in own), max(b for _, b in own)).words


@functools.lru_cache(maxsize=None)
def collated(unit):
    """`[(section, words given, their places, what follows them, collation)]`."""
    out = []
    for s in pw.sections(unit):
        if 'ausente' not in s['pts']:
            said, first, after = pa.given(s, 'pts')
            out.append((s, said, first, after, pa.collate(pw.text_of(s, 'vri').split(), said, 'pts', 'Ee')))
    return out


# ─────────────────────────────────────────────── the page
def test_a_hanging_hyphen_cuts_the_word():
    """Read on the scan: the book prints `sahajāta- . . .`, where GRETIL's file has `°`."""
    st = pw.stream('pts')
    for line in pp.CUT_AT_LINE_END:
        assert any(p[0] == line for p in st.pieces), line
    assert any(w.startswith('sahajāta°') for w in page('Dukap', 68, 5, 14))


def test_a_table_is_read_by_columns():
    words = ' '.join(page('Dukap', 108, 7, 19))
    assert 'purejāte ekaṃ, āsevane ekaṃ, kamme nava, vipāke nava, āhāre nava' in words     # its last row, too
    assert words.rstrip('.').endswith('vigate ekaṃ, avigate nava. anulomaṃ niṭṭhitaṃ')
    words = page('Tikap I', 1, 5, 17)
    assert [w for w in words if w.endswith('paccayo.')][:3] == ['hetupaccayo.', 'ārammaṇapaccayo.', 'adhipatipaccayo.']


def test_a_square_bracket_that_is_never_closed_hides_nothing():
    for k in range(230, 241):
        s = next(x for x in pw.sections('Paṭṭh III.1') if x['id'] == f'Paṭṭh III.1/{k}')
        assert len([w for w in pp.text(*pw.span(s, 'pts')).words if w != pp.MARK]) > 3, s['id']


# ─────────────────────────────────────────────── what is not the text
def test_the_editor_is_not_the_text():
    assert pp.ready('hetuyā nava (the rest as in the preceding). kusalo dhammo'.split()) == \
        ['hetuyā', 'nava', pp.MARK, 'kusalo', 'dhammo']


@pytest.mark.parametrize('printed, cut', [
    ('kammap.', 'kammap°'), ('nevavip.-navip.-dh.-dhammo', 'nevavip°'), ('(paṭisandhi).', 'paṭisandhi°')])
def test_an_abbreviation_without_its_sign(printed, cut):
    assert pp.ready([printed]) == [cut]


CLAUSE = 'kusalo dhammo kusalassa dhammassa {}paccayena paccayo '


@pytest.mark.parametrize('printed', ['hetu°', 'hetup.', '…pe…'])
def test_an_abbreviation_is_neither_reading_nor_omission(printed):
    assert notes(CLAUSE.format('hetu') + 'tīṇi', f'kusalo dhammo kusalassa dhammassa {printed} tīṇi') == [
        ('hetupaccayena paccayo', 'abbr.')]


def test_the_word_printed_after_a_cut_one_is_no_addition():
    """`adhipatip° paccayo. rāgaṃ`"""
    assert notes(CLAUSE.format('hetu') + 'tīṇi', 'kusalo dhammo kusalassa dhammassa hetup° paccayo tīṇi') == [
        ('hetupaccayena', 'abbr.')]


def test_a_count_by_initials_is_an_abbreviation():
    assert {r for _, r in notes('hetuyā satta ārammaṇe nava adhipatiyā dasa', 'h 7 ā 9 a 10')} == {'abbr.'}


def test_words_added_beside_a_mark_are_not_a_reading():
    base = 'dhammassa jhānapaccayena paccayo ahetukāni jhānaṅgāni khandhānaṃ jhānapaccayena paccayo'
    assert notes(base, 'dhammassa …pe… cakkaṃ ahetukāni jhānaṅgāni khandhānaṃ jhānapaccayena paccayo') == [
        ('jhānapaccayena paccayo', 'abbr.')]


def test_what_the_book_reads_and_what_it_lacks_are_told():
    assert notes('taṃ ārabbha rāgo uppajjati diṭṭhi uppajjati kusalo dhammo',
                 'taṃ ārabbha rāgo uppajjati domanassaṃ uppajjati dhammo') == [
        ('diṭṭhi', 'domanassaṃ'), ('kusalo', 'om.')]


# ─────────────────────────────────────────────── the whole of the PTS (criteria of the phase)
@pytest.mark.parametrize('unit', PRINTED)
def test_no_note_rests_on_an_abbreviation(unit):
    for s, said, _, _, got in collated(unit):
        for n in got.notes:
            if n.reading:
                there = ' '.join(said[n.start:n.stop])
                assert '°' not in there and '…' not in there, (s['id'], n, there)
            elif n.silence == 'om.' and said:            # at 0, before the first word or after it
                near = said[n.start:n.start + 2] if n.start else said[:1]
                assert '…' not in ' '.join(near) and '°' not in near[0], (s['id'], n)
        for p, (code, k) in enumerate(zip(got.says, got.page_of)):
            assert code != 'igual' or '°' not in said[k] and pp.MARK != said[k], (s['id'], p)


@pytest.mark.parametrize('unit', PRINTED)
def test_no_note_is_out_of_the_printed_pages(unit):
    for s, _, first, after, got in collated(unit):
        a, b = pw.span(s, 'pts')
        for n in got.notes:
            if n.reading:
                assert a <= min(first[n.start:n.stop]) and max(after[n.start:n.stop]) <= b, (s['id'], n)


def test_the_silences_of_the_trial_of_2026_12_21():
    """The general engine gave Eᵉ 11,554 readings in Paṭṭh I.3, of which 9,991 were silences told as
    omissions: there the book abbreviates."""
    got = [n for *_, z in collated('Paṭṭh I.3') for n in z.notes]
    omitted = sum(n.silence == 'om.' for n in got)
    assert omitted < 350 and sum(bool(n.reading) for n in got) < 1300
    says = [x for *_, z in collated('Paṭṭh I.3') for x in z.says]
    assert says.count('abbr.') > 40 * says.count('om.') and says.count('igual') > 12_000


def test_a_section_the_book_leaves_out_is_an_abbreviation():
    unit = next(s['unidad'] for s in pw.load()['secciones'] if s['pts'].get('ausente') == pw.ABBREVIATED
                and s['unidad'] not in PRINTED)
    got = pa.of_edition(unit, 'pts')
    assert not got.variants and not got.agree
    assert {x['Ee'] for x in got.quiet.values()} <= {'abbr.', 'fuera'}


def test_the_general_engine_still_leaves_it_out():
    """Only this path opens Eᵉ, and only in the Paṭṭhāna."""
    for unit in (*PRINTED, 'Paṭṭh IV.1', 'Yam I', 'Yam X', 'Nidd II'):
        assert engine.ee_out_of_scope(unit), unit
    assert all(s['unidad'].startswith('Paṭṭh') for s in pw.load()['secciones'])


# ─────────────────────────────────────────────── the counts (decision D2)
def test_the_counts_by_initials_are_compared_and_not_published():
    count, rows = measure.initials('Paṭṭh I.3')
    assert count['cuentas por iniciales|el mismo'] > 20 * count['cuentas por iniciales|otro'] == 20 * len(rows) > 0
