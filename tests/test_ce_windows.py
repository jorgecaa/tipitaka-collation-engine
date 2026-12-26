"""The windows of Cᵉ worked out beforehand (docs/PLAN-ventanas-ce.md)."""
import random

import pytest

np = pytest.importorskip('numpy')

from foureditions.alignment import ce_windows as cw, collate as co


def _window(uid: str, on: bool = True) -> tuple:
    """`(the words of Cᵉ collated with the unit, the report)`"""
    before, kept, co.CE_WINDOWS = co.CE_WINDOWS, {}, on
    real, abbreviate = co._overlong, co.abbreviate_after

    class Stop(Exception):
        pass

    def spy(base, text, siglum, report):
        kept[siglum] = [str(w) for w in text.split()]

    def stop(*_a, **_k):
        raise Stop
    co._overlong, co.abbreviate_after = spy, stop
    report, sheets = {}, {}
    try:
        units = co._units()
        txt = co.texts(units, co.locate(units, uid), report, sheets=sheets)
        try:
            co.variantes({k: v for k, v in txt.items() if k != 'ms'}, report, sheets)
        except Stop:
            pass
    finally:
        co._overlong, co.abbreviate_after, co.CE_WINDOWS = real, abbreviate, before
    return kept.get('Ce', []), report


def test_the_c_kernel_gives_what_the_python_reference_gives():
    fast = pytest.importorskip('foureditions.accelerators.books_fast')
    from foureditions.alignment import ce_windows_build as cb
    r = random.Random(7)
    for _ in range(300):
        n, m = r.randint(1, 14), r.randint(1, 14)
        v, c = (np.array([r.randrange(5) for _ in range(k)], np.int32) for k in (n, m))
        worth = np.array([[r.choice([.3, 1, 2] if a == b else [0, 0, .25, .7, 1.3, 2]) for b in range(5)]
                          for a in range(5)], np.float32)
        sv = np.array([r.choice([0, 0, 0, 1, 2]) for _ in range(n)], np.int8)
        sc = np.array([r.choice([0, 0, 0, 1, 2, 3]) for _ in range(m)], np.int8)
        args = v, c, worth, sv, sc, r.choice([0., 1.]), cb.GAP_OPEN, cb.GAP_NEXT, cb.UNLIKE
        assert fast.align(*args) == cb.align_py(*args)
        forms = [''.join(r.choice('abcd') for _ in range(r.randint(1, 9))).encode() for _ in range(12)]
        assert fast.similar(forms[:6], forms[6:], .5) == pytest.approx(cb.similar_py(forms[:6], forms[6:], .5))


@pytest.mark.parametrize('uid, first, last', [
    # two neighbours that say the same: the order of the book decides
    ('SN 25.7', 'cetanā suttaṃ', None), ('SN 46.50', 'dutiya aṅgasuttaṃ', None),
    ('SN 48.2', 'sotasuttaṃ', None), ('SN 26.5', 'vedanā suttaṃ', None),
    # Cᵉ prints the title after the verses
    ('Thag 1.12', None, 'mahāvacchattheragāthā'),
    # the vagga's title, which the base does not print, goes with no unit: «paṭipadā» is a word of the text
    ('AN 4.161', 'paṭipadāsuttaṃ', None), ('Tha-ap 233', 'udakāsanadāyakattherāpadānaṃ', None),
    # the closing title is the unit's before, also with the name shortened
    ('Ja 266', None, 'vātaggajātakaṃ'), ('Ja 267', 'siṅgīmigo', 'kakkaṭakajātakaṃ'), ('Ja 458', 'ekā nisinnā', None),
    # the Mahānipāta in another order: each jātaka with its own text
    ('Ja 541', None, None)])
def test_the_unit_is_collated_with_its_own_text(uid, first, last):
    words, _ = _window(uid)
    assert words
    assert first is None or ' '.join(words[:len(first.split())]) == first
    assert last is None or ' '.join(words[-len(last.split()):]) == last


def test_the_jatakas_that_ce_prints_in_another_order_do_not_take_each_other_s_text():
    places = [cw.bounds(f'Ja {n}')[0][0] for n in range(541, 548)]
    pages = [int(p.rsplit(':', 1)[1]) for p in places]
    # 544 khaṇḍahāla, 543 bhūridatta, 545, 546 vidhura, 542 ummagga
    assert pages[3] < pages[2] < pages[4] < pages[5] < pages[1] < pages[6]


def test_the_window_is_read_in_its_own_sheets_and_testimony_reads_the_same():
    from foureditions.alignment import testimony
    units = co._units()
    for uid in ('Vin VIII.56', 'SN 38.2', 'Ja 542'):
        i, sheets = co.locate(units, uid), {}
        co.texts(units, i, {}, sheets=sheets)
        pages = [r for r, _ in sheets['bjt']]
        (first, _), (last, _) = cw.bounds(uid)
        assert (pages[0], pages[-1]) == (first, last)
        assert [c for c, _, _ in testimony._pieces(units, i, 'bjt')] == pages


def test_off_the_window_is_that_of_the_general_rule(monkeypatch):
    monkeypatch.setattr(cw, 'bounds', lambda unit: pytest.fail('asked with the switch off'))
    monkeypatch.setattr(cw, 'sheets', lambda unit: pytest.fail('asked with the switch off'))
    assert _window('SN 25.7', on=False)[0]


def test_a_window_whose_words_have_moved_is_not_used_and_is_counted(monkeypatch):
    row = dict(cw._rows(cw.PATH)['SN 25.7'])
    row['from'] = [row['from'][0], row['from'][1] + 1, row['from'][2]]
    monkeypatch.setattr(cw, '_rows', lambda path: {'SN 25.7': row})
    cw._row.cache_clear()
    try:
        assert cw.bounds('SN 25.7') is None and cw.sheets('SN 25.7') is None
        words, report = _window('SN 25.7')
        assert report[cw.STALE] == 1
        assert words == _window('SN 25.7', on=False)[0]
    finally:
        cw._row.cache_clear()


def test_every_unit_collated_has_a_window_that_holds():
    from foureditions.alignment import own_path
    units = [u for u in co._units() if u.get('book') != 'Mil' and not own_path.whole(u['id'])
             and not co.in_quarantine(u)]
    assert not [u['id'] for u in units if cw.bounds(u['id']) is None]


def test_the_windows_enter_the_fingerprints(monkeypatch):
    from foureditions.apparatus import collated
    seen = []
    monkeypatch.setattr(collated, '_fingerprint_of', lambda routes, content=True: seen.extend(routes) or 'x')
    assert 'ventanas de Cᵉ' in collated.entries_fingerprint([])
    assert sum(str(r).endswith('ce-ventanas.json') for r in seen) == 1
    collated.collation_fingerprint([])
    assert sum(str(r).endswith('ce-ventanas.json') for r in seen) == 3
