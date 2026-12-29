"""The false readings of the hand list, looked for in the finished XML (`apparatus/xml_notes_blacklist.py`)."""
from foureditions.apparatus import xml_notes_blacklist as bl

ROW = {'unidad': 'X 1', 'testigo': 'Ee', 'posicion': 20, 'lema': 'nikkujjitaṃ vā', 'lectura': 'tassatthi vā'}
ABSENCE = {**ROW, 'lema': 'anāpatti', 'lectura': ''}


def test_the_same_reading_whatever_its_word_division():
    assert bl.compare(ROW, (20, 'nikkujjitaṃ vā', ['tass’ atthi vā'])) == bl.SAME
    assert bl.compare(ROW, (20, 'nikkujjitaṃ vā', ['x', 'tassatthi vā'])) == bl.SAME      # as compared, not as printed
    assert bl.compare(ROW, (20, 'nikkujjitaṃ vā', ['nikujjitaṃ vā'])) is None
    assert bl.compare(ABSENCE, (20, 'anāpatti', [])) == bl.SAME


def test_a_note_cut_otherwise():
    assert bl.compare(ROW, (21, 'nikkujjitaṃ vā ukkujjeyya', ['tassatthi vā ukkujjeyya'])) == bl.CUT
    assert bl.compare(ROW, (19, 'nikkujjitaṃ', ['tassatthi'])) == bl.CUT
    assert bl.compare(ABSENCE, (21, 'anāpatti bhikkhu', [])) == bl.CUT
    assert bl.compare(ABSENCE, (20, 'anāpatti', ['āpatti'])) is None
    assert bl.compare(ROW, (18, 'evaṃ', ['tassatthi vā'])) is None                          # beside it, not in its place


def test_one_good_word_of_a_long_false_reading():
    """SN 34.19, Eᵉ: `sāvatthi` for `sāvatthinidānaṃ`."""
    long = {**ROW, 'posicion': 7, 'lema': 'suttaṃ sāvatthinidānaṃ cattārome jhāyī', 'lectura': 'sātaccakārī sāvatthi cattārome jhāyī'}
    assert bl.compare(long, (5, 'sāvatthinidānaṃ', ['sāvatthi'])) is None


def test_the_place_has_moved():
    assert bl.compare(ROW, (20 + bl.NEAR, 'nikkujjitaṃ vā', ['tassatthi vā'])) == bl.MOVED
    assert bl.compare(ROW, (21 + bl.NEAR, 'nikkujjitaṃ vā', ['tassatthi vā'])) is None


def _xml(rdg):
    return ('<x><note type="collation-unit" status="collated" unit="X 1"/><note type="collation" n="1">t<app lemma="nikkujjitaṃ vā" '
            f'base-position="20">{rdg}</app></note><note type="collation-unit" unit="X 2"/><note type="collation" n="1">t'
            '<app lemma="nikkujjitaṃ vā" base-position="20"><rdg wit="Ee" reading="tassatthi vā"/></app></note></x>')


def test_only_reliable_ones_of_that_unit_and_edition(tmp_path):
    def told(rdg):
        for style in bl.STYLES:
            (tmp_path / style).mkdir(exist_ok=True)
            (tmp_path / style / 'a.xml').write_text(_xml(rdg), encoding='utf-16')
        return bl.run(str(tmp_path), [ROW, {**ROW, 'unidad': 'Y 1'}])
    back = told('<rdg wit="Ee" reading="tassatthi vā" at="1#2"/>')
    assert [(style, how) for style, how, *_ in back['found']] == [(style, bl.SAME) for style in bl.STYLES]
    assert back['looked for'] == 1 and 'WARNING: 2' in bl.told(back)
    for rdg in ('<rdg wit="Ee" reading="tassatthi vā" unreliable="true"/>', '<rdg wit="Se" reading="tassatthi vā"/>'):
        assert not told(rdg)['found'] and 'WARNING' not in bl.told(told(rdg))


def test_set_aside_in_the_finished_xml():
    """The listed reading goes after the mark; the edition beside it, and its other reading, stay."""
    from foureditions.apparatus.unknown import VISIBLE_MARK
    done = []
    note = ('<note type="collation" n="1" agree3="Ee Se" agree2="">Eᵉ Sᵉ tassatthi vā; Cᵉ absent<app lemma="nikkujjitaṃ vā" '
            'base-position="20"><rdg wit="Ce" silence="absent"/><rdg wit="Ee" reading="tassatthi vā"/>'
            '<rdg wit="Se" reading="tassatthi vā"/></app></note>')
    new = bl._note_without(note, {'Ee': [ROW]}, done)
    assert done == [ROW] and 'agree3="Se"' in new and new.count('unreliable="true"') == 1
    assert f'>Sᵉ tassatthi vā; Cᵉ absent {VISIBLE_MARK} Eᵉ tassatthi vā<app' in new
    gone = bl._note_without(note, {'Ce': [{**ROW, 'testigo': 'Ce', 'lectura': ''}]}, done)
    assert f'>Eᵉ Sᵉ tassatthi vā {VISIBLE_MARK} Cᵉ absent<app' in gone
    assert bl._note_without(note, {'Ee': [{**ROW, 'posicion': 21}]}, done) == note


def test_dots_are_no_peyyala():
    """Vin III 2: «inserts …pe…» where the PTS prints only dots. The edition beside it, which prints it, stays."""
    row, done = {'unidad': 'X 1', 'testigo': 'Ee', 'posicion': 20, 'lema': 'loke', 'signo': 'puntos'}, []
    note = ('<note type="collation" n="1" agree3="Ce Ee" agree2="">Cᵉ Eᵉ insert …pe…<app after="loke" base-position="20">'
            '<rdg wit="Ce" silence="absent"/><rdg wit="Ee" silence="absent"/></app></note>')
    new = bl._note_without(note, {'Ee': [row]}, done)
    assert done == [row] and 'agree3="Ce"' in new and '<rdg wit="Ee" silence="absent" unreliable="true"/>' in new
    assert '>Cᵉ inserts …pe… ' in new
    absence = note.replace('after=', 'lemma=')                                              # another claim: `loke` is missing
    assert bl._note_without(absence, {'Ee': [row]}, done) == absence
    assert bl._note_without(note, {'Ee': [{**row, 'posicion': 21}]}, done) == note
