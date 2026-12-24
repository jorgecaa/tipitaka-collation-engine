"""The bench of the Paṭṭhāna (`research/precision/measure_patthana_bench.py`; docs/PLAN-patthana.md,
phase 0): what is fabricated has one place only, the judge says what it must of notes written by hand,
and the frozen files are those of the record."""
import gzip
import hashlib
import json
import random

import pytest

from foureditions.research.precision import measure_patthana_bench as m

W = 'kusalo dhammo akusalassa dhammassa hetupaccayena paccayo sahajātā khandhā rūpānaṃ satta'.split()


def _change(t, a, b, printed, read, wait='note'):
    return {'t': t, 'a': a, 'b': b, 'print': printed, 'read': read, 'wait': wait, 'g': None}


def _outcomes(cs, notes, agree=()):
    done, judged = m.judge(W, cs, notes, set(agree))
    return [o for _, o in done], [v for *_, v in judged]


def test_a_true_note_and_a_silence():
    c = _change('termino', 4, 5, 'kammapaccayena', 'kammapaccayena')
    assert _outcomes([c], [(4, 5, 'kammapaccayena', '')]) == (['dicha'], ['cierta'])
    assert _outcomes([c], []) == (['callada'], [])
    assert _outcomes([c], [], agree=[4]) == (['acuerdo falso'], [])
    assert _outcomes([c], [(4, 5, 'hetu', '')]) == (['mal dicha'], ['otra lectura'])
    # a lemma wider than the change, with the base's words around it, says the same
    assert _outcomes([c], [(3, 6, 'dhammassa kammapaccayena paccayo', '')]) == (['dicha'], ['cierta'])


def test_a_made_up_note():
    assert _outcomes([], [(1, 2, 'dhammā', '')]) == ([], ['inventada'])
    assert _outcomes([], [(1, 2, '', 'om.')]) == ([], ['inventada'])


def test_an_abbreviation_is_no_reading_and_no_omission():
    c = _change('cortada', 4, 6, 'hetu…pe….', '', 'none')
    assert _outcomes([c], []) == (['respetada'], [])
    assert _outcomes([c], [(4, 6, '', 'abbr.')]) == (['respetada'], ['cierta'])
    assert _outcomes([c], [(4, 6, '', 'om.')]) == (['mal dicha'], ['abreviatura'])
    assert _outcomes([c], [(4, 5, 'hetu', '')]) == (['mal dicha'], ['abreviatura'])


def test_an_omission_told_in_part_or_elsewhere():
    c = _change('omision', 6, 9, '', '')
    assert _outcomes([c], [(6, 9, '', 'om.')]) == (['dicha'], ['cierta'])
    assert _outcomes([c], [(6, 8, '', 'om.')]) == (['en parte'], ['cierta'])
    assert _outcomes([c], [(6, 7, '', 'om.'), (7, 9, '', 'om.')]) == (['dicha'], ['cierta', 'cierta'])
    # `dhammo` is told missing and `dhammassa` read for `akusalassa`: together, the exact text
    c = _change('omision', 2, 3, '', '')
    assert _outcomes([c], [(2, 3, 'dhammassa', ''), (3, 4, '', 'om.')]) == (
        ['en otro sitio'], ['equivalente', 'equivalente'])


def test_what_is_planted_has_one_place():
    rng = random.Random(5)
    words = [rng.choice(W) for _ in range(6000)]
    cs = m.changes(words, m.RATES_OF['Ee'], random.Random(1))
    # `W` has one condition only: no neighbour to exchange it with
    assert {c['t'] for c in cs} == set(m.RATES_OF['Ee']) - {'movida'}
    assert all(x['b'] + m.APART <= y['a'] for x, y in zip(cs, cs[1:]))
    text = m.printed(words, [c for c in cs if c['t'] == 'omision']).split()
    assert len(text) == len(words) - sum(c['b'] - c['a'] for c in cs if c['t'] == 'omision')
    for c in cs:
        if c['t'] in ('omision', 'omision_larga'):
            for k in (-1, 1):
                a, b = c['a'] + k, c['b'] + k
                assert words[:a] + words[b:] != words[:c['a']] + words[c['b']:]
        elif c['t'] == 'adicion':
            extra = c['read'].split()[1:]
            assert extra[-1] != words[c['a']] and extra[0] != words[c['b']]


def test_a_moved_formula_is_exchanged_with_its_neighbour():
    words = ('kusalo dhammo uppajjati hetupaccayā abyākato dhammo ekaṃ khandhaṃ paṭicca '
             'uppajjati naārammaṇapaccayā satta khandhā rūpaṃ') .split() * 40
    cs = [c for c in m.changes(words, {'movida': 5}, random.Random(2))]
    assert cs and len(cs) % 2 == 0
    for g in {c['g'] for c in cs}:
        x, y = [c for c in cs if c['g'] == g]
        assert {x['read'], y['read']} == {'naārammaṇapaccayā', 'hetupaccayā'}
        assert (words[x['a']], words[y['a']]) == (y['read'], x['read'])


def test_a_convention_is_not_planted():
    assert m._convention('khaṇdhe', 'khandhe') and m._convention('avyākato', 'abyākato')
    assert not m._convention('hetupaccaya', 'hetupaccayā')


@pytest.mark.parametrize('part', m.PARTS)
def test_the_frozen_files_are_those_of_the_record(part):
    with open(m._path('.json'), encoding='utf-8') as fh:
        record = json.load(fh)
    with gzip.open(m._path(f'_{part}.jsonl.gz')) as fh:
        assert hashlib.sha256(fh.read()).hexdigest() == record['parts'][part]['sha256']
    other = record['parts'][m.PARTS[part == m.PARTS[0]]]['units']
    assert not set(other) & set(record['parts'][part]['units'])
    assert not set(m.SEEN) & set(record['parts']['reservado']['units'])
