"""The two checks that decide whether a claimed omission is told as reliable: the lemma looked for
in the edition's own text (`_Presence`) and the comparison by letters (`omission_heat`)."""
from __future__ import annotations

import pytest

BASE = ('ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati jetavane anāthapiṇḍikassa ārāme tatra kho bhagavā '
        'bhikkhū āmantesi bhikkhavoti bhadanteti te bhikkhū bhagavato paccassosuṃ bhagavā etadavoca '
        'rūpaṃ bhikkhave aniccaṃ vedanā aniccā saññā aniccā saṅkhārā aniccā viññāṇaṃ aniccaṃ evaṃ passaṃ '
        'bhikkhave sutavā ariyasāvako rūpasmimpi nibbindati nibbindaṃ virajjati virāgā vimuccati').split()


def _without(*gone: int) -> list:
    return [w for k, w in enumerate(BASE) if k not in gone]


def _find(witness: list, start: int, end: int, base: list = None) -> str:
    from foureditions.apparatus.collated import _Presence
    where = _Presence(base or BASE)
    where.add('se', ' '.join(witness))
    return where.find('se', start, end)


def test_presence_finds_the_words_between_their_neighbours():
    assert _find(BASE, 12, 13) == 'sides'
    # spelling and word division do not hide them
    spelled = ' '.join(BASE).replace('bhikkhave aniccaṃ', 'bhikkhave aniccam').replace('evaṃ passaṃ', 'evampassaṃ')
    assert _find(spelled.split(), 23, 24) == 'sides'


def test_presence_does_not_find_a_true_omission():
    assert _find(_without(12), 12, 13) == ''
    assert _find(_without(30, 31), 30, 32) == ''


def test_presence_on_one_side_when_the_other_neighbours_differ():
    k = BASE.index('paccassosuṃ')
    witness = BASE[:k + 1] + 'atha kho'.split() + BASE[k + 4:]
    assert _find(witness, k, k + 1) == 'one side'


def test_presence_in_a_passage_the_base_repeats_is_no_proof():
    """The base has the formula twice and the edition once. Where the edition has it, the words are
    found; where it lacks it, the copy left is not taken for the missing one."""
    formula = 'so evaṃ pajānāti khīṇā jāti'.split()
    base = BASE[:20] + formula + BASE[20:] + formula
    witness = BASE[:20] + formula + BASE[20:]
    assert _find(witness, 22, 23, base) == 'sides'
    assert _find(witness, len(base) - 3, len(base) - 2, base) == ''


def _heat(witness: list, start: int, end: int, base: list = None) -> str:
    from foureditions.apparatus import collated as cl
    pytest.importorskip('rapidfuzz')
    L, W = cl.letters(base or BASE), cl.letters(witness)
    accumulated = [0]
    for w in L:
        accumulated.append(accumulated[-1] + len(w))
    return cl.omission_heat(cl.heat(start, end, L, accumulated, ''.join(W),
                                    cl.zone_of(start, end, cl.moorings(L, W))))


@pytest.mark.parametrize('start,end', [(12, 13), (9, 10), (30, 32), (20, 26)])
def test_heat_tells_an_omission_from_words_that_are_there(start, end):
    """One word, a short one (`kho`), two, and six."""
    assert _heat(_without(*range(start, end)), start, end) == 'el testigo la salta'
    assert _heat(BASE, start, end) == 'el testigo la trae'


def test_heat_says_neither_when_other_words_stand_there():
    witness = BASE[:20] + 'cakkhuṃ sotaṃ ghānaṃ jivhā kāyo mano'.split() + BASE[26:]
    assert _heat(witness, 20, 26) == 'ni una ni otra'


def test_heat_needs_words_on_both_sides():
    from foureditions.apparatus import collated as cl
    assert _heat(_without(0), 0, 1) == 'sin contexto'
    assert cl.omission_heat(None) == 'sin contexto'
