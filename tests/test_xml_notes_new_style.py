"""The notes cut to the new style (`apparatus/xml_notes_new_style.py`)."""
import collections
import os

import pytest

from foureditions.apparatus import xml_notes_new_style as J
from foureditions.config.runtime import project_path

needs_dpd = pytest.mark.skipif(not os.path.exists(project_path('data', 'dpd', 'dpd.db')),
                               reason='needs the DPD')


def _note(n, visible, rdgs, lemma='', more=''):
    return (f'<note type="collation" n="{n}" q="0.99" agree3="Ce Ee" agree2="" concord="Be"{more}>{visible}'
            f'<app lemma="{lemma}" base-position="1">{rdgs}</app></note>')


def _rdg(wit, reading=None, more=''):
    return f'<rdg wit="{wit}" ' + (f'reading="{reading}"' if reading else 'silence="absent"') + f'{more}/>'


@needs_dpd
def test_kinds():
    assert J.kind_of('saṅkhāraṃ', 'saṃkhāraṃ') == J.NASAL
    assert J.kind_of('kathinaṃ', 'kaṭhinaṃ') == J.SPELLING
    assert J.kind_of('sūriyo', 'suriyo') == J.SPELLING
    assert J.kind_of('upekkhā', 'upekhā') == J.SPELLING
    assert J.kind_of('abyākatā', 'avyākatā') == J.SPELLING
    assert J.kind_of('mālā', 'malā') == J.SUBSTANTIVE            # two words of the DPD
    assert J.kind_of('cakkhuṃ', 'cakkhu') == J.SUBSTANTIVE       # grammatical form: collated in full
    assert J.kind_of('sammodi', 'sammodiṃsu') == J.SUBSTANTIVE
    assert J.kind_of('ca udāyi', 'cudāyi') == J.JOINING
    # compound against phrase is a variant
    assert J.kind_of('paṭhamaṃ jhānaṃ', 'paṭhamajjhānaṃ') == J.SUBSTANTIVE


def test_the_forms_of_a_note_of_the_vri():
    assert J.vri_forms('bahūpāyāsā (sī. syā. pī.)') == {'bahūpāyāsā'}
    assert J.vri_forms('sukhā seyyā (pī.), sukhaseyyo (ka.)') == {'sukhaseyyo'}
    assert J.vri_forms('patidissati (sī.) jā. 1.4.55, paṭidissatī (ka.)') == {'patidissati', 'paṭidissatī'}
    assert J.vri_forms('eko (ka) dve (?) dī. ni. 2.258') == set()


@needs_dpd
def test_a_spelling_that_the_vri_reports_too_is_shown():
    """MN 14: `bahūpāyāsā` of Sᵉ and Kᵉ, that the VRI gives from `sī.`. No other spelling is shown or hidden for it."""
    def shown(vri, after=' ādīnavo '):
        word = lambda n, lemma, form: (f'<seg type="collation" n="{n}">{lemma}</seg>'
                                       + _note(n, f'Sᵉ {form}', _rdg('Se', form), lemma))
        raw = ('<p><note type="collation-unit" status="collated" unit="MN 14">MN 14: 4 entries</note>'
               + word(1, 'sukhumaṃ', 'sukhūmaṃ') + ' ca ' + word(2, 'bahupāyāsā', 'bahūpāyāsā') + f',{after}{vri} ettha '
               + word(3, 'sukhumaṃ', 'sukhūmaṃ') + ' ca ' + word(4, 'pathaviṃ', 'paṭhaviṃ') + '</p>')
        new = J.cut(raw, lambda unit, n: ('Ce', 'Se'), collections.Counter())
        assert J.base_text(new) == J.base_text(raw)
        return [n for n in '1234' if f'<note type="collation" n="{n}"' in new]
    assert shown('<note>bahūpāyāsā (sī. syā. pī.)</note>') == ['1', '2', '4']
    # u→ū is told at the first word; the rest as always
    for other in ('', '<note>bahūpāyāsā (syā. pī.)</note>', '<note>bahupāyāso (sī.)</note>'):
        assert shown(other) == ['1', '4']
    assert shown('<note>bahūpāyāsā (sī.)</note>', ' ādīnavo ettha bhiyyo iti ') == ['1', '4']


@needs_dpd
def test_the_file_is_cut_and_the_base_stays():
    raw = ('<p><note type="collation-unit" status="collated" unit="SN 1.1">SN 1.1: 4 entries</note>evaṃ '
           '<seg type="collation" n="1">sūriyo</seg>' + _note(1, 'Eᵉ suriyo', _rdg('Ee', 'suriyo'), 'sūriyo')
           + ' ca <seg type="collation" n="2">sūriyo</seg>'
           + _note(2, 'Eᵉ suriyo', _rdg('Ee', 'suriyo'), 'sūriyo')
           + ' <hi rend="bold"><seg type="collation" n="3">gacchati</seg></hi>'
           + _note(3, 'Cᵉ Sᵉ insert kho ‖ Eᵉ absent', _rdg('Ce', 'gacchati kho') + _rdg('Se', 'gacchati kho')
                   + _rdg('Ee', None, ' unreliable="true"'), 'gacchati')
           + ' <seg type="collation" n="4">vadati</seg>'
           + _note(4, '‖ Eᵉ absent', _rdg('Ee', None, ' unreliable="true"'), 'vadati') + '</p>')
    told = collections.Counter()
    new = J.cut(raw, lambda unit, n: ('Ce', 'Ee', 'Se'), told)
    assert J.base_text(new) == J.base_text(raw)
    assert ' n="1"' in new and '>Eᵉ suriyo<' in new              # first occurrence
    assert ' n="2"' not in new and ' n="4"' not in new           # later; unverified alone
    assert '>Cᵉ Sᵉ insert kho<app' in new and 'unreliable' not in new and '‖' not in new
    assert 'agree3="Ce"' in new and 'unknown="Ee:absent"' in new
    assert 'SN 1.1: 2 entries' in new
    assert new.count('<seg ') == new.count('</seg>') == 2


@needs_dpd
def test_spelling_beside_a_variant_and_against_the_base():
    seen, told = {('Ee', 'ū→u'), ('Se', 'ū→u'), ('Ce', 'ū→u')}, collections.Counter()
    beside = _note(1, 'Cᵉ candimā; Eᵉ suriyo', _rdg('Ce', 'candimā') + _rdg('Ee', 'suriyo'), 'sūriyo')
    assert 'Cᵉ candimā; Eᵉ suriyo' in J.cut_note(beside, {'Ce', 'Ee', 'Se'}, seen, told)
    every = _note(2, 'Cᵉ Eᵉ Sᵉ suriyo', ''.join(_rdg(e, 'suriyo') for e in ('Ce', 'Ee', 'Se')), 'sūriyo')
    assert J.cut_note(every, {'Ce', 'Ee', 'Se'}, seen, told)
    assert J.cut_note(every, {'Ce', 'Ee', 'Se', 'Ke'}, seen, told) == ''


@needs_dpd
def test_a_spelling_of_the_pts_alone_is_told_once():
    """The model notes the spelling of its text where all the others agree against it."""
    seen, told = {('Ee', 'ū→u'), ('Ce', 'ū→u')}, collections.Counter()
    note = _note(1, 'Eᵉ suriyo', _rdg('Ee', 'suriyo'), 'sūriyo')
    every, others = {'Ce', 'Ee', 'Se'}, {'Ce', 'Se', 'Ms'}
    assert J.cut_note(note, every, seen, told) == ''                             # who agrees is not known
    assert J.cut_note(note, every, seen, told, False, {'Ce'}) == ''              # Sᵉ does not agree
    assert J.cut_note(note, {'Ce', 'Ee'}, seen, told, False, others) == ''       # one other edition is not all
    assert 'Eᵉ suriyo' in J.cut_note(note, every, seen, told, False, others)
    assert J.cut_note(note, every, seen, told, False, others) == ''              # the same word again
    alone = _note(2, 'Cᵉ suriyo', _rdg('Ce', 'suriyo'), 'sūriyo')
    assert J.cut_note(alone, every, seen, told, False, {'Ee', 'Se'}) == ''       # of the PTS only


def test_the_verb_agrees_with_the_editions_left():
    assert J.shown_text('Cᵉ Sᵉ insert kho; Eᵉ absent ‖ Kᵉ x', {'Ce', 'Ee'}) == 'Sᵉ inserts kho'
    assert J.shown_text('a … b] Eᵉ c', {'Ee'}) == ''


def test_nothing_is_written_in_pure_python(monkeypatch, tmp_path):
    """Jorge, 2026-12-13: regenerating in pure Python is forbidden in this repository."""
    from foureditions.apparatus import collated
    from foureditions.cli import build_cython
    monkeypatch.setattr(build_cython, 'not_compiled', lambda: ['foureditions.apparatus.unknown'])
    monkeypatch.setattr(collated, '_main', lambda argv: pytest.fail('it regenerated'))
    monkeypatch.setattr(collated, 'FINGERPRINT', str(tmp_path / 'HUELLA.json'))
    monkeypatch.setenv('COLACIONADA_SIN_CACHE', '1')
    for regenerate in (lambda: J.run(write=True, source=str(tmp_path), target=str(tmp_path / 'out')),
                       lambda: collated.main(['--all', '--force']), lambda: collated.main(['s0301m'])):
        with pytest.raises(SystemExit, match='unknown'):
            regenerate()
    assert not list(tmp_path.iterdir())


def test_what_runs_in_pure_python_is_told(monkeypatch):
    from foureditions.cli import build_cython
    monkeypatch.setenv('FOUREDITIONS_PURE_PY', '1')
    assert 'foureditions.apparatus.collated' in build_cython.not_compiled()


@needs_dpd
def test_the_coverage_leaves_out_what_the_style_does_not_owe():
    """Jorge, 2026-12-13: «también bajaría el universo de las lecturas»."""
    from foureditions.research.precision import measure_uncovered_sites as m
    assert m.outside('sūriyo', 'suriyo') and m.outside('ca udāyi', 'cudāyi')
    assert not m.outside('sammodi', 'sammodiṃsu')
    assert not m.outside('sammodi', '') and not m.outside('', 'kho')      # absences and additions stay


def test_the_coverage_leaves_out_the_titles():
    """Jorge, 2026-12-23: since `HEADINGS_NOT_VARIANTS` the XML does not owe them, and each one
    counted as a loss (Mᵉ, 17.9 % in the new style)."""
    from foureditions.apparatus import collated
    from foureditions.research.precision import measure_uncovered_sites as m
    entry = {'apartan': {'Ms': {'por': f'{collated.TITULO}: {collated.HEADING_ONLY}'},
                         'Se': {'por': 'puntaje 0.88, bajo el umbral 0.93'}}}
    aside = m.title_reasons([(entry, 4, 6)])
    assert aside == {'Ms': {4, 5}}                       # a score is still a loss
    titles = [True, True, False, False, False, False]
    assert m.only_title(0, 2, titles, set(), True) and m.only_title(0, 2, titles, set(), False)
    assert not m.only_title(1, 3, titles, set(), False)  # text differs besides the title
    assert m.only_title(4, 5, titles, aside['Ms'], False)
    assert not m.only_title(4, 5, titles, aside['Ms'], True)
    assert not m.only_title(2, 2, titles, aside['Ms'], False)
    # the own count of the Paṭṭhāna: only what the note set aside as a title says, and nothing if text is set aside there too
    title = (4, 5, 'anulomaṃ', '', f'{collated.TITULO}: {collated.HEADING_ONLY}')
    assert m.of_a_title('anulomaṃ', '', 4, 5, [title]) and not m.of_a_title('kātabbo', '', 4, 5, [title])
    assert not m.of_a_title('anulomaṃ', '', 4, 5, [title, (4, 5, 'anulomaṃ', 'nava', f'{collated.TITULO}: cuerpo de texto')])
    assert not m.of_a_title('anulomaṃ', '', 4, 5, [])


def test_a_complete_regeneration_ends_with_the_new_style(tmp_path, monkeypatch):
    """Jorge, 2026-12-14: «siempre debe generar xml de nuevo estilo». Not after a failure, nor
    without the review or the marking it reads. Then the lines of Cᵉ are calculated, and the false readings of the list are looked for in both."""
    from foureditions.apparatus import calculated_lines, collated, xml_notes_blacklist as blacklist
    from tipitaka_collation_engine import cli, dpd, resources, workspace
    for name in ('FOUREDITIONS_HOME', 'FOUREDITIONS_SALIDAS', 'FOUREDITIONS_ALINEADOR',
                 'FOUREDITIONS_COLMENA', 'PYTHONDONTWRITEBYTECODE'):
        monkeypatch.setenv(name, '')
    monkeypatch.setattr(dpd, 'require', lambda home: True)
    monkeypatch.setattr(resources, 'disk_message', lambda path: '')
    monkeypatch.setattr(resources, 'apply', lambda: {'cores': 1, 'free_cores': 1, 'workers': 1,
                                                     'memory_short': False})
    monkeypatch.setattr(workspace, 'prepare_full', lambda: None)
    status, made = [0], []
    monkeypatch.setattr(collated, 'main', lambda argv: status[0])
    monkeypatch.setattr(J, 'run', lambda write, source, target: made.append((write, source, target))
                        or {'target': target, 'counts': {'files': 61}})
    lined, looked = [], []
    monkeypatch.setattr(calculated_lines, 'write', lambda folder: lined.append((folder, len(made))))
    monkeypatch.setattr(blacklist, 'run', lambda folder: looked.append((folder, len(made))) or {'rows': 0, 'looked for': 0, 'found': []})
    run = lambda *more: cli.main(['regenerate', '--output', str(tmp_path), *more])
    assert run('--all') == 0
    assert made == [(True, str(tmp_path / 'tipitaka-collated'), str(tmp_path / 'tipitaka-new_style'))]
    assert run('--all', '--no-mark') == 0 and run('--all', '--no-review') == 0 and run('s0301m') == 0
    status[0] = 3
    assert run('--all') == 3 and len(made) == 1
    assert lined == looked == [(str(tmp_path), 1)]


@needs_dpd
@pytest.mark.parametrize('apart, joined', [
    ('naadhipatiyā', 'nādhipatiyā'), ('avitakkaavicāro', 'avitakkāvicāro'), ('saudako', 'sodako'),
    ('maghadevaambavane', 'maghadevambavane'), ('manussaubhatobyañjanako', 'manussubhatobyañjanako'),
    ('naabyākato', 'nāvyākato'), ('kusalo naanantare', 'kusalo nānantare')])
def test_vowels_in_contact_written_as_one_are_sandhi(apart, joined):
    assert J.kind_of(apart, joined) == J.kind_of(joined, apart) == J.JOINING


@needs_dpd
@pytest.mark.parametrize('a, b', [
    ('avitakkaavicāro', 'avitakkavicāro'), ('akaṇhaasukkaṃ', 'akaṇhasukkaṃ'), ('naakusalo', 'nakusalo'),
    ('naanantare', 'nanantare'), ('ekanavutito', 'ekanavuteito'), ('bahujanaarucito', 'bahujanarucito'), ('naakusalo', 'nākusalā')])
def test_a_negation_lost_or_a_misprint_is_a_variant(a, b):
    assert J.kind_of(a, b) == J.kind_of(b, a) == J.SUBSTANTIVE


@needs_dpd
def test_a_declared_abbreviation_is_not_shown_in_the_patthana():
    def cut(unit, reading, lemma='hetupaccayā', more=''):
        note = _note(1, f'Mᵉ {reading}', _rdg('Ms', reading) + more, lemma)
        return J.cut(f'<p><note type="collation-unit" unit="{unit}">{unit}: 1 entries</note>'
                     f'<seg type="collation" n="1">{lemma}</seg>{note}</p>', lambda u, n: ('Ce', 'Se'),
                     collections.Counter())
    assert '<app' not in cut('Paṭṭh VI.1', 'hetupaccayā saṅkhittaṃ')
    assert '<app' not in cut('Paṭṭh VI.1', 'vitthāretabbaṃ')
    assert '<app' in cut('Paṭṭh VI.1', 'ārammaṇapaccayā saṅkhittaṃ')           # another word besides
    assert '<app' in cut('Paṭṭh VI.1', 'vitthāretabbaṃ', 'kātabbaṃ')           # both declare it
    assert '<app' in cut('DN 22', 'hetupaccayā saṅkhittaṃ')                    # elsewhere it is text


@needs_dpd
def test_the_card_of_a_declared_abbreviation():
    def card(reading):
        note = _note(1, f'Cᵉ ārammaṇapaccayā; Mᵉ {reading}', _rdg('Ce', 'ārammaṇapaccayā') + _rdg('Ms', reading),
                     'hetupaccayā')
        return J.cut_note(note, {'Ce', 'Se'}, set(), collections.Counter(), True)
    assert 'unknown="Ms:base"' in card('hetupaccayā saṅkhittaṃ') and 'Mᵉ' not in card('hetupaccayā saṅkhittaṃ')
    assert 'unknown="Ms:abbreviated-passage"' in card('vitthāretabbā')


@needs_dpd
@pytest.mark.parametrize('a, b', [
    ('āraddhavīriyo', 'āraddhaviriyo'), ('vīriyaṃ', 'viriyaṃ'), ('vīriyindriyaṃ', 'viriyindriyaṃ'),
    ('vīriyampi', 'viriyam pi'), ('saddhāvīriyaṃ sati', 'saddhāviriyaṃ sati')])
def test_viriya_is_a_variant_in_every_word(a, b):
    """Jorge, 2026-12-25."""
    assert J.kind_of(a, b) == J.kind_of(b, a) == J.SUBSTANTIVE


@needs_dpd
def test_viriya_alike_on_both_sides_is_no_variant():
    assert J.kind_of('vīriyaṃ', 'vīriyaṅ') == J.NASAL and J.kind_of('vīriyam pi', 'vīriyampi') == J.JOINING
    assert J.kind_of('sūriyo', 'suriyo') == J.SPELLING


@needs_dpd
@pytest.mark.parametrize('a, b', [
    ('kathinuddhāro', 'kaṭhinuddhāro'), ('byākāsi', 'vyākāsi'), ('rajanīyā', 'rajaniyā'), ('bhojanīyaṃ', 'bhojaniyaṃ'),
    ('uddhariyyanti', 'uddharīyanti')])
def test_one_word_written_in_two_ways_is_a_spelling(a, b):
    """The DPD gives each form its own words, but they are one."""
    assert J.kind_of(a, b) == J.kind_of(b, a) == J.SPELLING


@needs_dpd
@pytest.mark.parametrize('a, b', [('tatheva', 'tattheva'), ('vattaṃ', 'vaṭṭaṃ'), ('pāṇaṃ', 'pānaṃ'), ('adu', 'ādu'),
                                  ('niyyāti', 'nīyāti'), ('tapanti', 'tappanti')])
def test_another_word_stays_a_variant(a, b):
    assert J.kind_of(a, b) == J.SUBSTANTIVE


@needs_dpd
def test_the_kind_is_told_by_the_form_compared_and_the_printed_one_is_shown():
    """`raw_form` (2026-12-28): `sandiṭṭhikam -pe- opanayikaṃ` is what the edition prints; the kind is that of the words."""
    raw = ('<note type="collation-unit" status="collated" unit="SN 1.1">SN 1.1: 2 entries</note>'
           '<seg type="collation" n="1">ceva</seg>'
           + _note(1, 'Cᵉ ceva; Eᵉ c’ eva', _rdg('Ce', 'cāpi') + _rdg('Ee', 'c’ eva', ' compared="ceva"'), 'ceva')
           .replace('Cᵉ ceva', 'Cᵉ cāpi')
           + ' <seg type="collation" n="2">gacchati</seg>'
           + _note(2, 'Eᵉ gacchati -pe- vadati', _rdg('Ee', 'gacchati -pe- vadati', ' compared="gacchati vadati"'),
                   'gacchati'))
    told = collections.Counter()
    new = J.cut(raw, lambda unit, n: ('Ce', 'Ee', 'Se'), told)
    assert 'Eᵉ gacchati -pe- vadati' in new
    assert told[f'{J.JOINING} | note anyway'] == 1 and told[f'{J.SUBSTANTIVE} | shown'] == 2
