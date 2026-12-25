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


@pytest.mark.parametrize('unit,siglum,printed,of_the_base', [
    ('SN 12.32', 'Ee', 'sāriputtam', 'sāriputtaṃ'),
    ('Kv I.5', 'Ce', 'kāmasaññojanātigā', 'kāmasaṃyojanātigā'),
])
def test_la_nota_conjunta_cita_la_grafia_de_la_edicion(unit, siglum, printed, of_the_base):
    """`SAME_OWN_SPELLING`: a word that is the base's by Jorge's list is cited as the edition prints it."""
    units, report, sheets = co._units(), {}, {}
    txt = co.texts(units, co.locate(units, unit), report, sheets=sheets)
    said = [v.readings[siglum].split() for v in co.variantes(txt, report, sheets, agree={}, quiet={}, collated=[])
            if v.readings.get(siglum) and of_the_base in v.base.split()]
    assert any(printed in words for words in said) and not any(of_the_base in words for words in said)
