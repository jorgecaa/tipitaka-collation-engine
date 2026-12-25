"""The word at the edge of a difference that is the base's, written in another way (`collate.SAME_AT_EDGES`)."""
import pytest

from foureditions.alignment import collate as co


def _parted(base: str, words: str, siglum: str = 'Ee') -> list:
    rows = [[co.Text(base.split()), co.Text(words.split())]]
    co._free_same_edges(rows, 0, ['Be', siglum], {})
    return [(str(b), str(w)) for b, w in rows]


@pytest.mark.parametrize('base,words,parts', [
    ('adāsahaṃ vippasannamanaṃ', 'adāpayiṃ vippasannamanan',
     [('adāsahaṃ', 'adāpayiṃ'), ('vippasannamanaṃ', 'vippasannamanan')]),                       # Tha-ap 358
    ('navakaṃ katamaṃ', 'kataman', [('navakaṃ', ''), ('katamaṃ', 'kataman')]),                  # an omission
    ('sabbalokassa yaṃ', 'sabbalokassā ti yan', [('sabbalokassa', 'sabbalokassā ti'), ('yaṃ', 'yan')]),
    ('oghaṃ tarissantīti', 'ogham tarissanti ti', [('oghaṃ', 'ogham'), ('tarissantīti', 'tarissanti ti')]),
])
def test_la_palabra_igual_del_borde_se_separa(base, words, parts):
    assert _parted(base, words) == parts


@pytest.mark.parametrize('base,words,siglum', [
    ('imaṃ supaciṇṇo', 'iman ti sūpaciṇṇo', 'Ee'),          # `ti` goes with the word before it (Ja 543)
    ('pāmojjaṃ yaṃ', 'pāmujjaṃ yañ', 'Ee'),                 # `-ñ` is not in Jorge's list
    ('adāsahaṃ vippasannamanaṃ', 'adāpayiṃ vippasannamanan', 'Se'),   # a final `n` is the PTS's alone
    ('ayaṃ', 'ayam pi', 'Ee'),                              # one word of the base: nothing to part
    ('evaṃ me', 'evam me', 'Ee'),                           # the same all of it
])
def test_lo_que_no_se_separa(base, words, siglum):
    assert _parted(base, words, siglum) == [(base, words)]


def test_no_se_pierde_ninguna_palabra_y_la_procedencia_sigue():
    words = [co.Word(w, (('Tha-ap I 284', n),)) for n, w in enumerate(('adāpayiṃ', 'vippasannamanan'), 1)]
    rows = [[co.Text('adāsahaṃ vippasannamanaṃ'.split()), co.Text(words)]]
    co._free_same_edges(rows, 0, ['Be', 'Ee'], {})
    assert [co.origin_of(w) for r in rows for w in r[1].split()] == [(('Tha-ap I 284', 1),), (('Tha-ap I 284', 2),)]


@pytest.mark.parametrize('siglum', ['Ee', 'Ke', 'Se'])
def test_tha_ap_358(siglum):
    units, report, sheets = co._units(), {}, {}
    txt = co.texts(units, co.locate(units, 'Tha-ap 358'), report, sheets=sheets)
    said = [(v.base, v.readings[siglum]) for v in co.variantes(txt, report, sheets) if siglum in v.readings]
    assert ('adāsahaṃ', 'adāpayiṃ') in said and not any('vippasannaman' in b for b, _ in said)


@pytest.mark.parametrize('unit,siglum,position,reading', [
    ('SN 12.32', 'Ee', 930, 'suppaṭividdhattā divasañce pahaṃ sāriputtam'),
    ('SN 12.32', 'Ee', 1021, 'rattidivāni ce pahaṃ sāriputtaṃ'),       # there the PTS prints it so
    ('Kv I.5', 'Ce', 534, 'karuṇe vimuttā kāmasaññojanātigā'),
])
def test_la_nota_conjunta_cita_la_grafia_de_la_edicion(unit, siglum, position, reading):
    """`SAME_OWN_SPELLING`: a word that is the base's by Jorge's list is cited as the edition prints it."""
    units, report, sheets = co._units(), {}, {}
    txt = co.texts(units, co.locate(units, unit), report, sheets=sheets)
    said = [v.readings[siglum] for v in co.variantes(txt, report, sheets, agree={}, quiet={}, collated=[])
            if v.position == position and siglum in v.readings]
    assert said == [reading]


def test_la_palabra_que_esta_en_los_dos_bordes_va_con_el_primero():
    """DN 1: Cᵉ has once what the base has at both ends; at the wrong one, an abbreviation was an omission."""
    base = 'evaṃnāmo evaṅgotto evaṃvaṇṇo evaṃnāmo'
    assert _parted(base, 'evannāmo', 'Ce') == [('evaṃnāmo', 'evannāmo'), ('evaṅgotto evaṃvaṇṇo evaṃnāmo', '')]


def test_solo_division_no_cita_un_trozo_de_palabra():
    before = 'tena kho pana samayena buddho bhagavā sāvatthiyaṃ viharati jetavane anāthapiṇḍikassa ārāme'
    after = 'atha kho te bhikkhū yena bhagavā tenupasaṅkamiṃsu upasaṅkamitvā ekamantaṃ nisīdiṃsu'
    txt = {key: f'{before} {words} {after}' for key, words in (
        ('vri', 'paṭipatti paridīpanāti bhikkhave vuccati'),
        ('pts', 'paṭipattiparidīpanā ti bhikkhave vuccanti'),
        ('se', 'paṭipatti paridīpitā āvuso bhāsitā'))}
    said = [v.readings['Ee'] for v in co.variantes(txt, {}, {}, agree={}, quiet={}, collated=[]) if 'Ee' in v.readings]
    assert said and not any(r.startswith('ti ') for r in said)


def test_un_pasaje_rechazado_devuelve_tambien_el_silencio_a_su_celda():
    silent, row, rest = ['a b', ''], ['c d', 'c d'], ['', 'e f g']
    co._close_at_mark([silent, row, rest], 0, [(row, rest, silent)], {})
    assert (silent, row, rest) == (['', ''], ['a b c d', 'c d e f g'], ['', ''])
