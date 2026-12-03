"""Phase 2 of docs/planes/PLAN-ediciones-sin-decir.md: the bench of fabricated truth
(`research/precision/measure_truth.py`), tried on fabricated texts and rows, where what each
route finds and what each way of taking the candidates does is known beforehand."""
import types

from foureditions.research.precision import measure_truth as m
from foureditions.verification import verify as ve

W = 'alfa bravo charlie delta echo foxtrot golf hotel'.split()       # the lemma is `foxtrot`
NONE = {'L0': False, 'L1': False, 'L1a': False, 'L1s': False, 'O0': False, 'R4': False, 'R20': False,
        'G': False}


def _row(kind='claim', truth=True, clase='lectura', sig='Se', **said):
    return {'kind': kind, 'truth': truth, 'clase': clase, 'sig': sig, 'unit': 'U 1', 'seed': 1,
            **NONE, **said}


# ─────────────────────────────────────────────── the ways of taking the candidates
def test_the_ways_from_what_each_route_said():
    # carried today by the three: no way changes it
    r = _row(L0=True, O0=True, G=True, R4=None, R20=None)
    assert set(m.ways(r).values()) == {3}
    # letters alone; its candidate is not counted as a second route where letters carries
    r = _row(L0=True, L1=True, L1a=True, L1s=True)
    assert m.ways(r) == {m.HOY: 1, m.LETRAS: 1, m.ANTE: 1, m.POST: 1, m.RENDIDA: 1, m.TODA4: 1,
                         m.TODA20: 1, m.AMBOS: 1, m.AMBOS_S: 1}
    # order gave up (no neighbour within 4 words) and general carries: judging the claim alone
    # it is carried with the neighbours sought 20 words away, not 4
    r = _row(G=True, R4=None, R20=True)
    assert m.ways(r) == {m.HOY: 1, m.LETRAS: 1, m.ANTE: 1, m.POST: 1, m.RENDIDA: 2, m.TODA4: 1,
                         m.TODA20: 2, m.AMBOS: 2, m.AMBOS_S: 2}
    # order decided no: only the ways that may turn a decided no carry it
    r = _row(G=True, R4=True, R20=True)
    assert m.ways(r) == {m.HOY: 1, m.LETRAS: 1, m.ANTE: 1, m.POST: 1, m.RENDIDA: 1, m.TODA4: 2,
                         m.TODA20: 2, m.AMBOS: 2, m.AMBOS_S: 2}
    assert m.passes(r, m.HOY) is False and m.passes(r, m.TODA20) is True


def test_letters_with_the_previous_word_or_with_the_next():
    # only «previous + reading» is once on the page
    r = _row(G=True, L1a=True)
    assert m.ways(r) == {m.HOY: 1, m.LETRAS: 2, m.ANTE: 2, m.POST: 1, m.RENDIDA: 1, m.TODA4: 1,
                         m.TODA20: 1, m.AMBOS: 2, m.AMBOS_S: 1}
    r = _row(G=True, L1s=True)
    assert m.ways(r) == {m.HOY: 1, m.LETRAS: 2, m.ANTE: 1, m.POST: 2, m.RENDIDA: 1, m.TODA4: 1,
                         m.TODA20: 1, m.AMBOS: 2, m.AMBOS_S: 2}


def test_nothing_is_passed_on_one_route():
    r = _row(G=True)
    assert not any(m.passes(r, w) for w in m.WAYS)
    assert not any(m.passes(_row(), w) for w in m.WAYS)


# ─────────────────────────────────────────────── the routes on fabricated texts
def test_what_the_routes_say_on_fabricated_texts():
    # the reading is there, and the word after it differs: letters fails, its candidate carries
    T = 'alfa bravo charlie delta echo oscar quebec hotel'.split()
    assert m.judge(W, 5, 6, 'lectura', 'oscar', T, 'Se') == {
        'L0': False, 'L1': False, 'L1a': True, 'L1s': False, 'O0': True, 'R4': None, 'R20': None,
        'G': False}
    # the word before the reading is the one that differs: the switch takes this one
    T = 'alfa bravo charlie delta quebec oscar golf hotel'.split()
    assert m.judge(W, 5, 6, 'lectura', 'oscar', T, 'Se') == {
        'L0': False, 'L1': True, 'L1a': False, 'L1s': True, 'O0': True, 'R4': None, 'R20': None,
        'G': False}
    # the witness reads as the base: nothing carries the claim
    assert m.judge(W, 5, 6, 'lectura', 'oscar', W, 'Se') == NONE
    # an omission the witness makes; the candidate of letters is not asked of an omission
    T = 'alfa bravo charlie delta echo golf hotel'.split()
    assert m.judge(W, 5, 6, 'omisión', '', T, 'Se') == {
        'L0': True, 'O0': True, 'R4': None, 'R20': None, 'G': True, **{k: False for k in ('L1', 'L1a', 'L1s')}}
    # …and one it does not make: nothing carries it, the candidate of order either
    assert m.judge(W, 5, 6, 'omisión', '', W, 'Se') == NONE


def test_an_addition_is_read_after_its_anchor():
    """An addition claims no word of the base: as in `caminos`, the lemma is empty at the point
    after the anchor (`foxtrot`), and the reading is only what it inserts."""
    adds = W[:6] + ['xray', 'yankee'] + W[6:]
    assert m.judge(W, 6, 6, 'adición (inserts X)', 'xray yankee', adds, 'Se') == {
        'L0': True, 'L1': True, 'L1a': True, 'L1s': True, 'O0': True, 'R4': None, 'R20': None,
        'G': True}
    # the word after what it inserts differs: letters fails; «anchor + reading» is once on the
    # page, «reading + next» is not; the order route carries it by similarity
    varies = W[:6] + ['xray', 'yankee', 'quebec'] + W[6:]
    said = m.judge(W, 6, 6, 'adición (inserts X)', 'xray yankee', varies, 'Se')
    assert (said['L0'], said['L1a'], said['L1s'], said['O0']) == (False, True, False, True)
    # the witness did not insert it
    assert m.judge(W, 6, 6, 'adición (inserts X)', 'xray yankee', W, 'Se') == NONE


def test_the_page_cut_around_the_site():
    bw = W * 4                                   # `foxtrot` at 5, 13, 21, 29
    Bp, ia, ip, T = m.page(bw, bw, 13, 14)
    assert (ia, ip) == (13, 14) and Bp == bw and T[13] == 'foxtrot'
    # a long book: `WINDOW` base words on each side of the site, and a page of the witness
    long_ = W * 60                                   # `foxtrot` at every index 8k + 5
    Bp, ia, ip, T = m.page(long_, long_, 101, 102)
    assert (ia, ip, len(Bp)) == (101, 102, 222) and Bp[101] == 'foxtrot'
    # a page of the witness: `BACK` words before the site and `FRONT` after the lemma
    assert T[101] == 'foxtrot' and T[-1] == long_[101 + m.FRONT] and len(T) == 101 + m.FRONT + 1


def test_whether_the_witness_reads_the_base():
    alt = types.SimpleNamespace
    book = types.SimpleNamespace(base=' '.join(W), alterations=(
        alt(witness='Se', desde=5, hasta=6, lectura='oscar'),
        alt(witness='Ee', desde=2, hasta=3, lectura='x'),
        alt(witness='Se', desde=1, hasta=2, lectura='Bravo')))      # the same by Jorge's list
    assert m.reads_base(book, 'Se', 5, 6) is False                 # altered by this witness
    assert m.reads_base(book, 'Se', 2, 3) is True                  # altered by another one
    assert m.reads_base(book, 'Se', 1, 2) is True                  # the same reading, in capitals
    assert m.reads_base(book, 'Se', 6, 8) is True


# ─────────────────────────────────────────────── the tables
def test_the_tables_on_fabricated_rows(capsys):
    rows = [
        _row(kind='claim', truth=True, sig='Ee', L0=True, G=True),                 # passes today
        _row(kind='claim', truth=True, sig='Ee', G=True, L1=True, R20=True),       # with the candidates
        # false, and passes with the candidate of letters
        _row(kind='claim', truth=False, sig='Ee', G=True, L1=True),
        _row(kind='control-lectura', truth=False, sig='Ee', O0=True),              # one route alone
        _row(kind='control-repetición', truth=False, clase='omisión', sig='Ke', O0=True, G=True),
        {'kind': 'error', 'lectura': 'libro mal formado', 'unit': 'U 9', 'seed': 1},
    ]
    S = m.summarize(rows, {'books': 3})
    assert S['errors'] == {'books': 3, 'books_not_made': 1, 'first': rows[-1]}
    d = S['by class and kind']
    # true: one passes today, both with letters with one neighbour or with the order at 20
    assert d['lectura · claim · true'] == {'n': 2, m.HOY: 1, m.LETRAS: 2, m.ANTE: 1, m.POST: 1,
                                           m.RENDIDA: 1, m.TODA4: 1, m.TODA20: 2, m.AMBOS: 2,
                                           m.AMBOS_S: 2}
    # false: none passes today; the candidate of letters lets one in
    assert d['lectura · claim · false'] == {'n': 1, m.HOY: 0, m.LETRAS: 1, m.ANTE: 0, m.POST: 0,
                                            m.RENDIDA: 0, m.TODA4: 0, m.TODA20: 0, m.AMBOS: 1,
                                            m.AMBOS_S: 0}
    assert d['lectura · control-lectura · false']['n'] == 1 and not any(
        d['lectura · control-lectura · false'][w] for w in m.WAYS)
    assert d['omisión · control-repetición · false'] == {'n': 1, **{w: 1 for w in m.WAYS}}
    assert S['by witness']['lectura · Ee · claim · true'] == d['lectura · claim · true']
    assert 'lectura · Ee · claim · false' in S['by witness'] and 'omisión · Ke · claim · true' not in S['by witness']
    out = capsys.readouterr().out
    assert 'lectura: claims that pass (two of three routes), by way' in out
    assert 'omisión, by witness' in out


def test_the_bench_takes_the_units_of_the_sample():
    from foureditions.research.precision import concord_bench
    from foureditions.verification import calibration
    assert set(m.units(small=True)) == set(concord_bench.UNITS)
    assert set(m.units('sample')) == set(calibration.SAMPLE)
    assert set(m.units()) == set(calibration.SAMPLE) | set(m.OTHER)
    assert len(m.units()) > len(m.units('sample')) > len(m.units(small=True))
