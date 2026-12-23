"""The verdicts read on a printed page belong to a place of the text, not to a note number
(docs/PLAN-omisiones.md, phase 3)."""
import collections

import pytest

from foureditions.apparatus import unknown as U

CHECKED = [{'nota': 'SN 1.1|4', 'testigo': 'Ee', 'lema': 'bhikkhu', 'posicion': 20},
           {'nota': 'SN 1.1|9', 'testigo': 'Ce', 'lema': 'tatra'}]                      # not placed
READ = [{'nota': 'SN 1.1|2', 'testigo': 'Se', 'lema': 'atha kho', 'posicion': 12,
         'veredicto': 'OTHER', 'lectura': 'atho'}]


@pytest.fixture
def files(monkeypatch):
    rows = {U.CHECKED_OMISSIONS: CHECKED, U.SILENCE_VERDICTS: READ}
    monkeypatch.setattr(U, '_verdict_rows', lambda file, key: rows[file])
    cached = (U.checked_omissions, U.silence_verdicts, U.unplaced_verdicts)
    for f in cached:
        f.cache_clear()
    yield
    for f in cached:
        f.cache_clear()


def _xml(first: int) -> tuple:
    """One unit with two notes numbered from `first`, and their entries in the record."""
    notes = ((12, 'atha kho', 'Se'), (20, 'bhikkhu', 'Ee'))
    raw = '<note type="collation-unit" status="collated" unit="SN 1.1">SN 1.1: 2 entries</note>'
    record = {}
    for n, (position, lemma, e) in enumerate(notes, first):
        raw += (f'{lemma}<note type="collation" n="{n}" concord="Be">Kᵉ x<app lemma="{lemma}" '
                f'base-position="{position}"><rdg wit="Ke" reading="x"/></app></note> ')
        record[f'SN 1.1|{n}'] = {
            'cotejados': ['Ke', e], 'lecturas': {'Ke': {'lectura': 'x'}}, 'callan': {},
            'apartan': {e: {'que': {'silencio': 'om.'}, 'por': 'puntaje 0.40, bajo el umbral 0.93',
                            'como': 'ni una ni otra'}}}
    return raw, record


def test_renumbering_the_notes_changes_no_verdict(files):
    results = []
    for first in (1, 57):
        raw, record = _xml(first)
        told = collections.Counter()
        out = U.values_of(raw, record, {}, told)
        assert len(out) == 2
        assert told['omisiones comprobadas en la página'] == 1
        assert told['omisiones apartadas leídas en la página: OTHER'] == 1
        assert told['veredictos de página sin sitio, no aplicados'] == 1
        results.append(([out[k] for k in sorted(out)], told))
    assert results[0] == results[1]


def test_a_verdict_is_applied_only_at_its_place_and_on_its_lemma(files):
    def at(position, lemma='bhikkhu', unit='SN 1.1'):
        return U.with_checked('Ee:absent', U.place_of(unit, position), lemma, collections.Counter())
    assert at('20') == at(20, 'eko bhikkhu') == 'Ee:absent-checked'
    assert at('21') == at('20', 'bhagavā') == at('20', unit='SN 1.2') == at(None) == 'Ee:absent'
    # the row without a place is not applied, not even to the note with its old number
    assert U.with_checked('Ce:absent', U.place_of('SN 1.1', 9), 'tatra', collections.Counter()) == 'Ce:absent'


def test_what_the_check_found_is_read_from_the_record_and_not_from_the_score():
    same_score = U.refuted_reason() + ' bajo el umbral 0.93'
    entry = {'apartan': {'Ce': {'por': 'puntaje 0.71, bajo el umbral 0.93', 'como': 'el testigo la trae'},
                         'Se': {'por': same_score, 'como': 'ni una ni otra'},
                         'Ke': {'por': 'otra razón', 'como': 'el testigo la trae'},
                         'Ee': {'por': same_score}}}                 # a record from before
    value = U.with_refuted('Ce:absent Se:absent Ke:absent Ee:absent', entry, {}, collections.Counter())
    assert value == 'Ce:absent-refuted Se:absent Ke:absent Ee:absent-refuted'


def test_the_list_made_by_hand_goes_by_place(monkeypatch):
    from foureditions.verification import silence as S
    rows = U.by_place([{'nota': 'SN 1.1|4', 'testigo': 'Ee', 'lema': 'bhikkhu', 'posicion': 20,
                        'veredicto': 'HAS'}, {'nota': 'SN 1.1|5', 'testigo': 'Ee', 'veredicto': 'OMITS'}])
    assert len(rows) == 1
    monkeypatch.setattr(S, '_reviewed', lambda: rows)
    assert S._by_hand('SN 1.1', '20', 'bhikkhu', 'Ee')['veredicto'] == 'HAS'
    assert S._by_hand('SN 1.1', 20, 'bhagavā', 'Ee') is None
    assert S._by_hand('SN 1.1', 21, 'bhikkhu', 'Ee') is None
    assert S._by_hand('SN 1.1', None, 'bhikkhu', 'Ee') is None


def test_every_placed_verdict_stands_on_a_place_of_its_own():
    for file, key in ((U.CHECKED_OMISSIONS, 'omisiones'), (U.SILENCE_VERDICTS, 'veredictos')):
        placed = [x for x in U._verdict_rows(file, key) if x.get('posicion') is not None]
        assert placed and len(U.by_place(placed)) == len(placed)
