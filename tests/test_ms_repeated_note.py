"""The Ms note and the others', on one lemma once trimmed, are one note (`collated._join_repeated`,
2026-12-22): Kv I.76 «dasamavaggo», Paṭṭh III.1 «anantarapaccayo» and 152 places more."""
import pytest

from foureditions.alignment.collate import Variant
from foureditions.apparatus import collated as cl


def _case(base: str, others: dict, ms: tuple, excluded=(), **more):
    """The others' note 0 on the whole of `base` and the Ms note 1 on `ms` = (first, last, reading). The notes
    count their place in the unit; the variants, in the paragraph (`Variant.position`)."""
    words, (a, b, reading) = base.split(), ms
    lemma = ' '.join(words[a - 1:b])
    said = lambda t: {'lectura': t} if t else {'silencio': 'om.'}
    notes = [{'_k': 0, 'lema': base, 'posicion': 40 + len(words), 'callan': {'Ms': 'otro'}, 'concuerda': [],
              'testigos': {s: said(t) for s, t in others.items()}},
             {'_k': 1, 'lema': lemma, 'posicion': 40 + b, 'testigos': {'Ms': said(reading)},
              'puntajes': {'Ms': 0.96}, 'paginas': {'Ms': 'kv10.8:7.7'},
              'direcciones': {'Ms': {'start': ('kv10.8:7.7', 1), 'end': ('kv10.8:7.7', 1)}}}]
    record = {'notas': notes}
    variants = {0: (Variant(len(words), base, others, {}, **more), 'x', 1, None),
                1: (Variant(1, lemma, {'Ms': reading}, {}), 'x', 2, None)}
    out = {k: ('why', '', 0.9, '') for k in excluded}
    cl._join_repeated(record, variants, out, {}, set(), {}, ({}, {(1, 'Ms'): ('confirmada', '')}))
    return record['notas'], variants, out


BASE = 'niṭṭhitā dasamavaggo samādānahetukathā'
OTHERS = {'Se': 'samādānahetukakathā', 'Ce': 'niṭṭhitā samādānahetukathā'}


def test_ms_enters_the_note_trimmed_to_its_lemma():
    notes, variants, _ = _case(BASE, OTHERS, (2, 2, ''), excluded=[(0, 'Se')])
    assert [n['_k'] for n in notes] == [0] and list(variants) == [0]
    v, front, back = cl.trimmed_variant(variants[0][0], ['Ce', 'Ms'])
    assert (v.base, v.readings) == ('dasamavaggo', {'Ce': '', 'Ms': ''})
    cl.trim_note(notes[0], front, back)
    assert notes[0]['lema'] == 'dasamavaggo' and notes[0]['testigos']['Ms'] == {'silencio': 'om.'}
    assert notes[0]['puntajes']['Ms'] == 0.96 and 'Ms' not in notes[0]['callan']


def test_the_ms_reading_and_its_address_are_not_trimmed():
    notes, variants, _ = _case('eko anantarapaccayo dve', {'Ce': 'eko anantaraṃ dve'},
                               (2, 2, 'anantara'))
    v, front, back = cl.trimmed_variant(variants[0][0], ['Ce', 'Ms'])
    assert (v.base, v.readings) == ('anantarapaccayo', {'Ce': 'anantaraṃ', 'Ms': 'anantara'})
    cl.trim_note(notes[0], front, back)
    assert notes[0]['testigos'] == {'Ce': {'lectura': 'anantaraṃ'}, 'Ms': {'lectura': 'anantara'}}
    assert notes[0]['direcciones']['Ms']['start'] == ('kv10.8:7.7', 1)


def test_a_set_aside_ms_stays_set_aside():
    _, _, out = _case(BASE, OTHERS, (2, 2, ''), excluded=[(0, 'Se'), (1, 'Ms')])
    assert set(out) == {(0, 'Se'), (0, 'Ms')}


@pytest.mark.parametrize('excluded, more', [([], {}), ([(0, 'Se')], {'always': ('Ce',)})])
def test_two_notes_that_do_not_coincide_stay_apart(excluded, more):
    """Sᵉ keeps the whole lemma; a `throughout` is not trimmed."""
    notes, _, _ = _case(BASE, OTHERS, (2, 2, ''), excluded=excluded, **more)
    assert [n['_k'] for n in notes] == [0, 1]
