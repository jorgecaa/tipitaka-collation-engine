"""The data of the collation in C (docs/modules.md, «Data in C») gives what the Python gives."""
import dataclasses
import difflib
import pickle
import random

import pytest

from foureditions.alignment import (bounds, bounds_settle, collate, colony, cython_aligner, patthana_align,
                                    patthana_milestones, sequences)

needs_c = pytest.mark.skipif(collate._marked_fast is None, reason='needs the compiled accelerators')
WORDS = ('kho ahaṃ evaṃ evam nahāru nhāru bhagavā bhagavato iti ti assa evamassa evamme me na paṭihaññati '
         'nappaṭihaññati āvuso yena yenāvuso hi nahi taṇhā tamhā tesaṃyeva tesaññeva tesaṃ yeva ñeva bhagavāti '
         'bhagavati etad avoca etadavoca Evaṃ hotīti hoti samaṃ sāmaṃ sa āmaṃ suttamme').split()


def some(r, words, most, least=0):
    return [r.choice(words) for _ in range(r.randint(least, most))]


def both(monkeypatch, module, switch, function, *args):
    """What `function` gives with the switch on, after seeing that it gives the same with it off."""
    monkeypatch.setattr(module, switch, True)
    in_c = function(*args)
    monkeypatch.setattr(module, switch, False)
    assert in_c == function(*args), (function.__name__, args)
    monkeypatch.setattr(module, switch, True)
    return in_c


@needs_c
def test_c_is_what_runs_unless_python_is_asked_for(monkeypatch):
    for name in ('FOUREDITIONS_ALINEADOR', 'FOUREDITIONS_COLMENA'):
        monkeypatch.delenv(name, raising=False)
    assert cython_aligner.on() and colony._fast_requested()
    for name in ('FOUREDITIONS_ALINEADOR', 'FOUREDITIONS_COLMENA'):
        monkeypatch.setenv(name, 'python')
    assert not cython_aligner.on() and not colony._fast_requested()


@needs_c
def test_a_word_in_c_is_its_text_and_keeps_its_origin():
    w = collate.Word('evaṃ', (('p1', 3),))
    assert w == 'evaṃ' and hash(w) == hash('evaṃ') and {w: 1}['evaṃ'] == 1
    assert tuple(collate.origin_of(w)) == (('p1', 3),)
    again = pickle.loads(pickle.dumps(w))
    assert again == w and tuple(collate.origin_of(again)) == (('p1', 3),)


def test_a_variant_is_still_a_frozen_dataclass():
    v = collate.Variant(3, 'evaṃ', {'Se': 'evam'}, {'Se': (None, '')})
    assert dataclasses.replace(v, position=4).position == 4 and v.position == 3
    assert pickle.loads(pickle.dumps(v)) == v
    with pytest.raises((dataclasses.FrozenInstanceError, AttributeError)):
        v.position = 5


@needs_c
def test_the_table_by_word_and_edition_is_a_dict_of_dicts():
    r, table, plain = random.Random(1), collate._per_word(), {}
    for _ in range(20000):
        p, s, x, k = r.randint(0, 200), r.choice('ABCDEFGHIJ'), r.choice([None, 'a', 'b']), r.random()
        if k < .5:
            table.setdefault(p, {})[s] = x
            plain.setdefault(p, {})[s] = x
        elif k < .6:
            table[p], plain[p] = {s: x}, {s: x}
        elif k < .8:
            q = p + r.randint(0, 9)
            table.fill(p, q, s, x)
            for i in range(p, q + 1):
                plain.setdefault(i, {})[s] = x
            assert set(table.on_all(p, q)) == set.intersection(*(set(plain[i]) for i in range(p, q + 1)))
        else:
            assert (table.get(p) or {}) == (plain.get(p) or {}) and (p in table) == (p in plain)
    copy = collate._per_word()
    collate._merge_per_word(copy, table)
    assert table == plain and copy == plain and pickle.loads(pickle.dumps(table)) == plain


@needs_c
def test_the_numbers_of_the_words_are_those_of_a_dict():
    from foureditions.accelerators import ids_fast
    r, ids, plain = random.Random(2), ids_fast.Ids(), {}
    for _ in range(20000):
        w = ''.join(r.choice('abcāṃé𑀅') for _ in range(r.randint(0, 5)))
        w = collate.Word(w) if r.random() < .3 else w
        assert (w in ids) == (w in plain)
        if r.random() < .5:
            assert ids.number(w) == plain.setdefault(str(w), len(plain))
    assert ids.words() == list(plain) and {type(w) for w in ids.words()} == {str}


def test_the_blocks_are_those_of_difflib():
    r = random.Random(3)
    for n in range(1500):
        most = 460 if n % 5 == 0 else 40
        k = r.randint(2, 12)
        a, b = ([r.randint(0, k) if r.random() < .8 else r.randint(0, 300) for _ in range(r.randint(0, m))]
                for m in (60, most))
        if n % 2:
            a, b = [str(x) for x in a], [str(x) for x in b]
        for junk in (True, False):
            real = difflib.SequenceMatcher(None, a, b, autojunk=junk)
            assert sequences.blocks(a, b, junk) == [tuple(m) for m in real.get_matching_blocks()]
            assert sequences.ratio(a, b, junk) == real.ratio()
            assert sequences.opcodes(a, b, junk) == real.get_opcodes()


@needs_c
def test_the_division_of_the_base_is_given_the_same():
    r = random.Random(4)
    joined = 0
    for _ in range(3000):
        base = some(r, WORDS, 18)
        base += [x + y for x, y in zip(base, base[1:]) if r.random() < .15]
        base += [x[:-1] + r.choice('aāiīuūeoṃm') + y[1:] for x, y in zip(base, base[1:]) if r.random() < .15]
        said = []
        for w in some(r, WORDS, 18) + r.sample(base, min(len(base), 6)):
            k = r.randint(1, len(w))
            said += [w[:k], w[k:]] if r.random() < .4 and k < len(w) else [w]
        got = []
        for function in (collate._join_divisions, collate._join_divisions_py):
            collate._LOOSE['base'], report = None, {}
            text = function(' '.join(base), ' '.join(said), report)
            got.append((str(text), report))
        assert got[0] == got[1], (base, said)
        joined += sum(got[0][1].values())
    assert joined > 1000


@needs_c
def test_the_same_reading_is_decided_the_same(monkeypatch):
    r, letters = random.Random(5), 'aāiīuūeokgṅcjñṭḍṇtdnpbmṃṁyrlvshh  \nM\tĀṂ'
    same = 0
    for _ in range(20000):
        a = ''.join(r.choice(letters) for _ in range(r.randint(0, 14)))
        b = ''.join(r.choice(letters) if r.random() < .1 else x for x in a)
        siglum = r.choice(['Ee', 'Se', ''])
        same += both(monkeypatch, collate, 'PREP_IN_C', collate.same_reading, a, b, siglum)
        both(monkeypatch, collate, 'PREP_IN_C', collate._identical_key, a, siglum)
        both(monkeypatch, collate, 'PREP_IN_C', collate._spelling, a)
    assert 1000 < same < 19000


@needs_c
def test_the_marked_text_and_the_small_tables(monkeypatch):
    r, mark = random.Random(6), collate._SENTINEL
    words, found = ['evaṃ', 'evam', 'me', 'sutaṃ', 'ekaṃ'], [0, 0, 0]

    def same(function, *args):
        return both(monkeypatch, collate, 'ROWS_IN_C', function, *args)
    for _ in range(6000):
        text = [mark if r.random() < .15 else w for w in some(r, words, 30)]
        i = r.randint(0, len(text))
        said = [w for w in text[i:i + r.randint(0, 9)] if w != mark]
        j = r.randint(0, len(said))
        before, passage = said[:j], said[j:]
        found[0] += same(collate._written_without_mark, text, [collate.canonical_sandhi(w) for w in before], passage)
        found[1] += bool(same(collate._own_marks, text, before, passage))
        found[2] += same(collate._without_mark_at_site, text, before, passage, some(r, words, 1, 1))
        same(collate._ahead_similarity, text[:12], said)
        same(collate._spelled_pairs, text[:12], said)
    assert min(found) > 200


@needs_c
def test_the_pairs_of_words_with_their_weights_and_at_marks(monkeypatch):
    r = random.Random(7)
    for _ in range(2000):
        base, said = some(r, WORDS, 12), some(r, WORDS, 12)
        marks = {r.randint(0, 12) for _ in range(r.randint(0, 3))}
        both(monkeypatch, collate, 'ROWS_IN_C', collate._pairs_free_at_marks, base, said, marks)
        both(monkeypatch, collate, 'ROWS_IN_C', collate._weighted_pairs, base, said, [r.random() for _ in base])


@needs_c
def test_the_letters_of_an_edge(monkeypatch):
    r = random.Random(8)
    for _ in range(6000):
        a, b = (''.join(r.choice('abcm') for _ in range(r.randint(0, 14))) for _ in range(2))
        for function in (bounds.distance, bounds._anchored, bounds.common_run, bounds_settle.in_order):
            both(monkeypatch, bounds, 'IN_C', function, a, b)
        both(monkeypatch, bounds, 'IN_C', bounds._rate_up_to, a, b, r.random())
        words, text, lo = some(r, WORDS, 6), some(r, WORDS, 25), r.randint(0, 3)
        both(monkeypatch, bounds, 'IN_C', bounds._match, words, text, lo, r.randint(lo, 28), r.randint(0, 28))


@needs_c
def test_the_tables_of_the_patthana(monkeypatch):
    r = random.Random(9)
    words = ('na hetu hetupaccayā dhammo dhammaṃ paṭicca uppajjati tīṇi nava kusalo akusalo vipāko paccayo '
             'paṭisandhikkhaṇe paṭisandhi khandhā ca dve ekaṃ nahetu neva sahajāta sahajātapaccayā').split()
    for _ in range(2000):
        base = some(r, words, 14)
        said = [w[:max(2, len(w) - 3)] if r.random() < .1 else w for w in base if r.random() > .15]
        said += some(r, words, 2)
        marks = [frozenset(r.sample(range(len(x) + 1), r.randint(0, min(2, len(x))))) for x in (base, said)]
        cut = frozenset(j for j in range(len(said)) if r.random() < .12)
        args = tuple(base), tuple(said), *marks, cut
        assert patthana_align._path(*args) == patthana_align._path_py(*args)

        def milestone():
            return (r.randint(0, 1), r.randint(0, 3), r.randint(-1, 1), *(r.randint(0, 2) for _ in range(7)))
        b, t = ([milestone() for _ in range(r.randint(0, 15))] for _ in range(2))
        both(monkeypatch, patthana_milestones, 'TABLES_IN_C', patthana_milestones._between, b, t, 0, len(b), 0, len(t))
