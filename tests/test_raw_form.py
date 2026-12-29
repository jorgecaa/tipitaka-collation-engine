"""Each reading as its edition prints it, and its exact place on the page (`raw_form`, `word_place`; Jorge, 2026-12-28)."""
import collections

import pytest

from foureditions.apparatus import raw_form as rf, word_place as wp


@pytest.mark.parametrize('sig, raw, written', [
    ('Ee', "pañcah' ākārehi", 'pañcah’ ākārehi'),
    ('Ee', "avandi 'haṃ.", 'avandi ’haṃ'),
    ('Ee', 'Brāhmaṇā va,', 'brāhmaṇā va'),
    ('Ee', 'dhammā-Saṃkilesikā', 'dhammā-saṃkilesikā'),
    ('Ee', 'kaṇṭa- kadhānaṃ', 'kaṇṭakadhānaṃ'),                    # a word broken at the end of a line
    ('Ee', 'avītarāgo ti-pa-duve', 'avītarāgo ti-pa-duve'),        # «pa» here is no mark
    ('Ee', 'bālôpamaṃ', 'bālôpamaṃ'),
    ('Ce', 'sarīranti’vā', 'sarīranti’vā'),
    ('Ce', '‘Yannūnāhaṃ', 'yannūnāhaṃ'),
    ('Ke', 'sanṭānetuṁ', 'santānetuṃ'),
])
def test_a_reading_is_written_as_printed(sig, raw, written):
    assert rf.plain(rf.printed(raw, sig)) == written


@pytest.mark.parametrize('sig, raw, written', [
    ('Ke', 'viharati… tatra kho', 'viharati… tatra kho'),          # Jorge: «…pe…» here «es no respetar el texto crudo»
    ('Ke', 'pahānāya . pe . ayaṁ', 'pahānāya . pe . ayaṃ'),
    ('Se', 'pahānāya .pe. ayaṁ', 'pahānāya .pe. ayaṃ'),
    ('Ce', 'sotaṃ -pe- ghānaṃ -pe-', 'sotaṃ -pe- ghānaṃ'),         # a mark at the end is not of the reading
    ('Ee', 'dutiyajjhānaṃ --pe-- tatiyajjhānaṃ', 'dutiyajjhānaṃ --pe-- tatiyajjhānaṃ'),
    ('Ee', 'ca . . . pe . . . ayaṃ', 'ca . . . pe . . . ayaṃ'),
    ('Ee', 'vivekanissitaṃ ║ pa [pe] ║ sammādiṭṭhim', 'vivekanissitaṃ pa sammādiṭṭhim'),
    ('Ms', 'hetuyā ekaṁ …pe… avigate', 'hetuyā ekaṃ …pe… avigate'),
])
def test_a_mark_is_the_one_the_edition_prints(sig, raw, written):
    form = rf.printed(raw, sig)
    assert rf.plain(form) == written
    assert 'pe' not in rf.letters(form)                            # and it is no word of the reading


@pytest.mark.parametrize('raw, shown, written', [
    ("lohitaṃkamayañ c' eva", '-ṅka-', '-ṃka-'),
    ("tass' eva", 'eva', 'eva'),
    ('pahānāya .pe. ayaṁ', '…pe… ayaṃ', '.pe. ayaṃ'),
    ('nivutam', 'nivutaṃ', 'nivutam'),
    ('attavettanabhatohamasmi', '-tta-', None),                    # twice in the word: left as it is
])
def test_what_a_note_shows_of_it(raw, shown, written):
    got = rf.piece(rf.printed(raw, 'Ee'), shown)
    assert (got and rf.plain(got)) == written


def test_a_note_written_once_stays_when_it_is_written_again():
    """Vibh I.6: the hyphen of `-pe-` is not that of a word cut."""
    form = rf.printed('jarāmaraṇaṃ -pe- tena vuccati', 'Ce')
    once = rf.plain(rf.piece(form, '…pe… tena vuccati'))
    assert once == '-pe- tena vuccati' == rf.plain(rf.piece(form, once))
    assert rf.plain(rf.piece(rf.printed('āyasmantaṃ', 'Ce'), '-yasman-')) == '-yasman-'


def test_editions_that_print_it_otherwise_go_apart():
    told = collections.Counter()
    forms = {'Ee': [rf.printed("c' eva", 'Ee')], 'Ce': ['ceva'], 'Se': ['ceva']}
    assert rf.rewrite('Cᵉ Eᵉ Sᵉ ceva', forms, set(), told) == 'Cᵉ Sᵉ ceva; Eᵉ c’ eva'
    assert rf.rewrite('ca] Cᵉ Eᵉ insert ceva; Kᵉ absent', forms, {'Ce'}, told) == 'ca] Eᵉ inserts c’ eva; Kᵉ absent'
    assert rf.rewrite('Cᵉ inserts …pe…', forms, {'Ce'}, told) == 'Cᵉ inserts …pe…'      # a mark alone is no reading


class _Page(wp._Edition):
    """An edition of these words, without a sheet behind."""

    def __init__(self, sig, words):
        self.sig, self.sheets, self.told_at = sig, {}, {}
        self.words, self.run, self.raw = words.split(), None, []
        self.at = [('X 1', k) for k in range(1, len(self.words) + 1)]
        self.index = {a: k for k, a in enumerate(self.at)}


def _printed(rdg, page, lemma='x'):
    a = {k: x or y for k, x, y in wp._ATTR.findall(rdg)}
    return wp._as_printed(rdg, a, (0, 1, a['reading']), page, lambda: ([], [], []), lemma, collections.Counter())


def test_the_form_compared_is_kept(monkeypatch):
    monkeypatch.setattr(wp, '_raw', lambda ed, i, j: "Katam' assa")
    rdg, form, out = _printed('<rdg wit="Ee" reading="katamassa" at="X 1#2-3" at-check="division" raw="Katam\' assa"/>',
                              _Page('Ee', 'evaṃ katam assa hoti'))
    assert not out and 'reading="katam’ assa"' in rdg and 'compared="katamassa"' in rdg


def test_half_a_word_of_the_edition_is_no_reading(monkeypatch):
    """SN 6.5, Kᵉ: `atha`, where it prints `athakho`."""
    monkeypatch.setattr(wp, '_raw', lambda ed, i, j: '')
    assert _printed('<rdg wit="Ke" reading="atha"/>', _Page('Ke', 'evaṃ athakho bhagavā'))[2]
    assert not _printed('<rdg wit="Ke" reading="athakho"/>', _Page('Ke', 'evaṃ athakho bhagavā'))[2]


def test_without_pages_nothing_is_set_aside():
    assert not _printed('<rdg wit="Ee" reading="atha"/>', _Page('Ee', ''))[2]


def test_the_place_of_a_reading_and_of_an_absence():
    """AN 3.19: Eᵉ prints «adhigantuṃ vā» where the base has a fourth «adhigataṃ», and its page ends there."""
    from foureditions.apparatus import xml_notes
    import os
    path = os.path.join(xml_notes.XML, 's0402m2.mul.xml')
    if not os.path.exists(path):
        pytest.skip('no published XML')
    with open(path, encoding='utf-16', newline='') as fh:
        raw = fh.read()
    a = raw.index(' unit="AN 3.19"')
    a = raw.rindex('<note', 0, a)
    text = raw[a:raw.index('<note type="collation-unit"', a + 10)]
    told = {}
    new = wp.place_unit('AN 3.19', text, told)
    assert wp._bare(new) == wp._bare(text)
    assert 'gap-words="adhigantuṃ ^ vā"' in new and ' line="' in new and ' paragraph="' in new
    assert wp._bare(wp.place_unit('AN 3.19', new, {})) == wp._bare(text)
    assert 'errores' not in told


def test_a_word_counts_only_with_its_very_letters():
    """Jorge: «solo vale la palabra EXACTA»."""
    assert rf.letters('viriya') != rf.letters('vīriya')
    assert wp._anywhere(_Page('Ee', 'evaṃ vīriya hoti'), 'viriya', rf.letters) == []
    assert wp._anywhere(_Page('Ee', 'evaṃ vīriya hoti'), 'vīriya', rf.letters) == [(1, 1)]


def _confirmed(monkeypatch, sig, printed, form, at='X 1#2'):
    """`confirmed`, with one page whose text is `printed`."""
    from foureditions.sources import raw_map
    tokens = printed.split()
    monkeypatch.setattr(raw_map, 'sheet', lambda s, ref: (tokens, tokens, list(range(len(tokens)))))
    page = _Page(sig, printed)
    page.sheets, page.told_runs = {'X 1': tuple(tokens)}, {}
    return wp.confirmed(page, form, at)


@pytest.mark.parametrize('sig, printed, form, where', [
    ('Ce', 'ca, sabbāni pe’tāni abhibhavitvā', 'sabbāni tāni', ''),                    # Tha-ap 2: no mark in `pe’tāni`
    ('Ce', 'ca, sabbāni pe’tāni abhibhavitvā', 'sabbāni pe’tāni', 'place'),
    ('Ee', 'ayaṃ hoti II. KĀLO. Yasmiṃ', 'hoti kālo', ''),                              # SN 46.53: a heading
    ('Ee', 'buddha- pamukhassa bhikkhusaṃghassa', 'buddhapamukhassa', 'place'),
    ('Ee', 'mayā paṭihaṅ- khāmi navañ-ca', 'paṭihaṅkhāmi', 'place'),
    ('Ee', 'dhamme pa jānanto, bhajitabbe', 'pajānanto', 'place'),
    ('Ee', 'evaṃ pariṇamiṃ ║ la-pe ║ upekhā', 'pariṇamiṃ upekhā', 'place'),
    ('Se', 'akatupāsano (pts. pat (dkp), 99) bhīru', 'akatupāsano bhīru', 'place'),
    ('Ke', 'viharati… tatra kho', 'viharati… tatra', 'place'),
    ('Se', 'evaṃ viriyaṁ hoti', 'vīriyaṃ', ''),
])
def test_the_last_word_is_of_the_edition_s_own_text(monkeypatch, sig, printed, form, where):
    """Jorge, 2026-12-28: what is not confirmed is marked unreliable, and the new style does not show it."""
    assert _confirmed(monkeypatch, sig, printed, form) == where


def test_a_word_of_another_part_of_the_page_does_not_confirm(monkeypatch):
    text = 'kho evaṃ ' + 'na hoti ' * 6 + 'bhikkhu'
    assert _confirmed(monkeypatch, 'Se', text, 'bhikkhu') == 'page'
    assert _confirmed(monkeypatch, 'Se', text, 'bhikkhu', None) == 'unit'


def test_what_is_not_confirmed_is_marked_and_leaves_the_text(monkeypatch):
    monkeypatch.setattr(wp, '_as_printed', lambda rdg, *a: (rdg, None, False))
    monkeypatch.setattr(wp, 'confirmed', lambda ed, form, at: '' if form == 'hoti kālo' else 'place')
    note = ('<note type="collation" n="1" agree3="Ce Ee" agree2="">Cᵉ hotu; Eᵉ inserts kālo<app lemma="hoti" base-position="9">'
            '<rdg wit="Ce" reading="hotu"/><rdg wit="Ee" reading="hoti kālo"/></app></note>')
    new = wp._note_as_printed(note, {'Ce': _Page('Ce', 'hotu'), 'Ee': _Page('Ee', 'hoti kālo')}, None, {})
    assert '<rdg wit="Ee" reading="hoti kālo" unreliable="true"/>' in new and '<rdg wit="Ce" reading="hotu"/>' in new
    assert '>Cᵉ hotu ‖ Eᵉ hoti kālo<app' in new and 'agree3="Ce"' in new
