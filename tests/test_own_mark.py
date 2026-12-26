"""The marks of the witness and of its neighbours: `SILENCE_AT_OWN_MARK` (a silence goes to the
witness's own «…pe…», not to another copy of the passage) and `NEIGHBOUR_MARKS_OUT` (a mark of the
neighbouring unit does not make a silence an abbreviation)."""
from __future__ import annotations

import difflib
from pathlib import Path
import random

import pytest

from foureditions.alignment import collate

ROOT = Path(__file__).resolve().parents[1]
needs_units = pytest.mark.skipif(not (ROOT / 'data' / 'derived' / 'foureditions.json').is_file(),
                                 reason='needs the derived units table')
needs_c = pytest.mark.skipif(collate._rows_fast is None, reason='needs the compiled accelerators')
WORDS = ('evaṃ me sutaṃ sutam bhikkhave bhikkhu bhikkhū āpattiyo āpattiyoti paṭicchannāyo '
         'paṭicchannāyopi appaṭicchannāyopi apaṭicchannāyopi parimāṇā parimāṇāyo aparimāṇāyo ca '
         'kho pana taṃ saṅgho').split()


# -- the two loops in C ------------------------------------------------------------------------

@needs_c
def test_the_pairs_are_the_same_in_c_and_in_python(monkeypatch):
    """With `Word`s, as the collation gives them: C takes exact `str` only, and with plain words
    this passed while every real unit failed (2026-12-26)."""
    dice = random.Random(89)
    for _ in range(80):
        base = [collate.Word(dice.choice(WORDS)) for _ in range(dice.randint(1, 60))]
        witness = [collate.Word(w) for w in base if dice.random() < .8] or [collate.Word('ca')]
        weights = [.05 + 1 / dice.randint(1, 4) for _ in base]
        out = []
        for compiled in (True, False):
            monkeypatch.setattr(collate, 'ROWS_IN_C', compiled)
            out.append(collate._weighted_pairs(base, witness, weights))
        assert out[0] == out[1]
        assert all(a < c and b < d for (a, b), (c, d) in zip(out[0], out[0][1:]))


@needs_c
def test_no_word_alike_is_left_out_before_measuring_it():
    near = set(collate._rows_fast.close_words(WORDS, WORDS, collate.ALIKE))
    for i, a in enumerate(WORDS):
        for k, b in enumerate(WORDS):
            if min(len(a), len(b)) > 3 and \
                    difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() >= collate.ALIKE:
                assert (i, k) in near, (a, b)


# -- the rule, on a made-up table --------------------------------------------------------------

def _sections():
    """Base: the same thirty words three times, each time about another thing, and a close.
    Witness: the first; the second up to its mark and on with the third; the close."""
    common = [f'padaṃ{chr(97 + k)}' for k in range(26)]
    first, second, third = (['atha', name] + common[:12] + [name + 'yo', name + 'pi'] + common[12:]
                            for name in ('paṭhama', 'dutiya', 'tatiya'))
    close = [f'osānaṃ{chr(97 + k)}' for k in range(15)]
    size, mark = len(first), len(first) + 15
    return first + second + third + close, first + second[:15] + third[15:] + close, mark, size


def _table(base, witness, size):
    """As CollateX may pair them: what follows the mark, with the second; the third, silent."""
    def row(b, w):
        return [collate.Text([collate.Word(b)]), collate.Text([collate.Word(w)]) if w else '']
    return [row(b, w) for b, w in zip(base[:2 * size], witness)] + \
        [row(b, '') for b in base[2 * size:3 * size]] + \
        [row(b, w) for b, w in zip(base[3 * size:], witness[2 * size:])]


def _run(own, marks=frozenset(), shift=0):
    base, witness, mark, size = _sections()
    rows, report = _table(base, witness, size), {}
    before = [list(map(str, r)) for r in rows]
    collate._silence_at_own_mark(rows, 0, ['Be', 'Ce'], shift, set(marks), own(mark), report)
    for j, words in ((0, base), (1, witness)):              # no word is lost, or moved
        assert ' '.join(str(r[j]) for r in rows if r[j]).split() == words
    return rows, before, report, mark, size


def test_the_silence_goes_to_the_mark_of_the_witness():
    rows, _before, report, mark, size = _run(lambda mark: {mark})
    assert report == {'silencio llevado a la marca del testigo': 1}
    runs = collate._alone_in_rows(rows, 0)
    assert len(runs) == 1
    b, n, w, m = runs[0]
    assert (n, m) == (size, 0)                              # one section, silent, in one piece
    assert w == mark


@pytest.mark.parametrize('own', [lambda mark: set(), lambda mark: {mark - 9}])
def test_without_a_mark_there_the_table_stays(own):
    rows, before, report, _mark, size = _run(own)
    assert collate._unexplained(collate._alone_in_rows(rows, 0), own(size + 15), set(), 75) == size
    assert [list(map(str, r)) for r in rows] == before and not report


def test_a_text_over_the_limit_is_left_and_said(monkeypatch):
    monkeypatch.setattr(collate, 'OWN_MARK_CELLS', 100)
    rows, before, report, _mark, _size = _run(lambda mark: {mark})
    assert [list(map(str, r)) for r in rows] == before
    assert report == {'texto demasiado largo para llevar el silencio a la marca': 1}


def test_a_silence_beside_the_edge_needs_words_on_both_sides(monkeypatch):
    """Ud 6.6, Eᵉ: one word before the cut made of the edge of a page an abbreviation."""
    monkeypatch.setattr(collate, 'OWN_MARK_ANCHOR', 60)
    rows, before, report, _mark, _size = _run(lambda mark: {mark})
    assert [list(map(str, r)) for r in rows] == before and not report


# -- the units they were made for --------------------------------------------------------------

def _entries(unit):
    units = collate._units()
    sheets, report = {}, {}
    text = collate.texts(units, collate.locate(units, unit), report, sheets=sheets)
    return collate.variantes(text, report, sheets), report


def _rows(unit):
    return [(v.position, str(v)) for v in _entries(unit)[0]]


@needs_units
def test_vin_vi_89_the_joined_sections_go_with_the_third(monkeypatch):
    """Cᵉ, «2-3.»: «…āpajjati parimāṇāyo paṭicchannāyo -…pe…- parimāṇāyo paṭicchannāyopi
    apaṭicchannāyopi. so saṅghaṃ…»."""
    entries, report = _entries('Vin VI.89')
    assert report['silencio llevado a la marca del testigo'] == 3               # Sᵉ, Kᵉ, Cᵉ
    text = {v.position: str(v) for v in entries}
    assert 'parimāṇāyo Ce' in text[238]
    assert 'abbr. Ce' in text[271]                          # section 2, silent after the mark
    assert 'apaṭicchannāyopi Ce' in text[473]               # section 3, read
    assert text[630] == 'bhikkhu ] abbr. Ee | om. Ce'       # «idha pana bhikkhave sambahulā»
    monkeypatch.setattr(collate, 'SILENCE_AT_OWN_MARK', False)
    before = dict(_rows('Vin VI.89'))
    assert 'paṭicchannāyo parimāṇāyo paṭicchannāyopi apaṭicchannāyopi Ce' in before[239]
    assert 'abbr. Ce' in before[473]


@needs_units
@pytest.mark.parametrize('unit', ['MN 115', 'Vin I.34', 'Ud 6.6'])
def test_units_the_rule_made_worse_are_not_touched(unit, monkeypatch):
    """MN 115 (Cᵉ) and Vin I.34 (Sᵉ, Kᵉ): cuts at a mark of the base alone told words the edition
    prints as absent. Ud 6.6 (Eᵉ): the edge of a page."""
    after = _rows(unit)
    monkeypatch.setattr(collate, 'SILENCE_AT_OWN_MARK', False)
    assert after == _rows(unit)


@needs_units
def test_sn_15_15_the_marks_of_the_suttas_before_open_nothing(monkeypatch):
    """Cᵉ does not print «viharati»; fifteen marks of the suttas before it on the page let a false
    span pass, and the omission was not told."""
    def told():
        return [z for _p, z in _rows('SN 15.15') if z.startswith('viharati ]') and 'om. Ce' in z]
    assert len(told()) == 1
    monkeypatch.setattr(collate, 'NEIGHBOUR_MARKS_OUT', False)
    assert not told()
