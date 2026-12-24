"""`measure_in_full_content`: what the editions read inside a passage written out
(docs/PLAN-peyyalas-ce.md, phase 5)."""
from foureditions.alignment import collate as co
from foureditions.research.precision import measure_in_full_content as M


def _found(a: str, b: str) -> list:
    a, b = a.split(), b.split()
    return [(' '.join(a[i1:i2]), ' '.join(b[j1:j2])) for i1, i2, j1, j2 in M.compare(co, a, b)]


def test_a_reading_and_a_word_that_one_lacks_are_rows():
    assert _found('so imameva kāyaṃ passati', 'so imameva kāyaṃ jānāti') == [('passati', 'jānāti')]
    assert _found('so imameva kāyaṃ passati', 'so kāyaṃ passati') == [('imameva', '')]


def test_the_same_reading_written_otherwise_is_not():
    assert _found('evaṃ yeva kho', 'evaññeva kho') == []


def test_what_is_lacking_at_the_edge_or_in_a_part_is_told_apart():
    a, b = 'eka dve tīṇi'.split(), 'eka dve tīṇi cattāri'.split()
    assert M.kind_of((3, 3, 3, 4), a, b, False, False) == 'lacks, at the edge'
    assert M.kind_of((3, 3, 3, 4), a, b, True, False) == 'lacks, written in part'
    assert M.kind_of((1, 1, 1, 2), a, b, False, True) == 'lacks'
    assert M.kind_of((1, 2, 1, 2), a, b, True, True) == 'reads'


def _vri(monkeypatch, *places):
    from foureditions.alignment import index
    monkeypatch.setattr(index, 'search', lambda e, q, n: [
        (k, f'x:{k}', t) for k, t in enumerate(places) if q in t])
    monkeypatch.setattr(index, 'neighbors', lambda e, row, n: places[row])


BEFORE, AFTER = 'puna caparaṃ bhikkhave bhikkhu', 'evampi kho bhikkhave viharati'


def test_the_passage_of_the_vri_is_borrowed_with_its_places(monkeypatch):
    whole = f'{BEFORE} kāyaṃ paccavekkhati {AFTER}'
    _vri(monkeypatch, f'{BEFORE}…pe… {AFTER}', whole, whole)
    assert M.borrowed(co, BEFORE, AFTER) == (['kāyaṃ', 'paccavekkhati'], ['x:1', 'x:2'])


def test_with_two_texts_in_the_vri_none_is_chosen(monkeypatch):
    _vri(monkeypatch, f'{BEFORE} kāyaṃ paccavekkhati {AFTER}', f'{BEFORE} cittaṃ pajānāti {AFTER}')
    assert M.borrowed(co, BEFORE, AFTER)[0] is None


def test_a_passage_the_vri_never_writes_is_not_borrowed(monkeypatch):
    _vri(monkeypatch, f'{BEFORE}…pe… {AFTER}')
    assert M.borrowed(co, BEFORE, AFTER)[0] is None
