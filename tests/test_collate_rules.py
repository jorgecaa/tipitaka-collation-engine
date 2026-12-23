"""Rules of `alignment.collate` on minimal cases: the silences set aside, the absorbed reading
and the vowel junctions (audit of 2026-12-21)."""
from __future__ import annotations

import pytest

BEFORE = 'ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati jetavane '
AFTER = ' tatra kho bhikkhū āmantesi bhadante paccassosuṃ'


def _quiet(base: str, witness: str) -> tuple:
    from foureditions.alignment import collate as c
    quiet, report = {}, {}
    c.variantes({'vri': BEFORE + base + AFTER, 'se': BEFORE + witness + AFTER}, report,
                agree={}, quiet=quiet, collated=[])
    return quiet, report


def test_half_a_reordering_is_not_written_as_an_omission():
    quiet, report = _quiet('khemo maggo', 'maggo khemo')
    assert report['cambios de orden partidos'] == 1
    assert [x['Se'] for x in quiet.values()] == ['otro']


def test_a_silence_beside_the_witness_text_is_not_written_as_an_omission():
    """`_class_b` sets aside the silence of a row; `_hush` reads the same map."""
    from foureditions.alignment import collate as c
    row, quiet = ['maggo', ''], {}
    args = (quiet, {'Be': 'maggo', 'Se': ''}, 3, 'maggo', [], set(), {'Se': (0, 5)}, 2, row)
    c._hush(*args, {}, {id(row): {'Se'}})
    assert quiet == {3: {'Se': 'otro'}}


def test_a_true_omission_is_still_written_as_one():
    quiet, _ = _quiet('khemo maggo', 'khemo')
    assert [x['Se'] for x in quiet.values()] == ['om.']


def _coherence(*entries) -> tuple:
    from foureditions.alignment import collate as c
    report = {}
    out = c._coherence([c.Variant(p, b, r, {}) for p, b, r in entries], report)
    return [(v.base, v.readings) for v in out], report


def test_an_absorbed_reading_is_shared_out_for_every_witness():
    out, report = _coherence(
        (1, 'dukkhasamudayaṃ', {'Ee': 'dukkhasamudayam ariyasaccam',
                                'Ce': 'dukkhasamudayam ariyasaccam'}),
        (2, 'ariyasaccaṃ', {'Ee': '', 'Ce': ''}))
    assert out == [('dukkhasamudayaṃ', {'Ee': 'dukkhasamudayam', 'Ce': 'dukkhasamudayam'}),
                   ('ariyasaccaṃ', {'Ee': 'ariyasaccam', 'Ce': 'ariyasaccam'})]
    assert report['coherencia: lectura repartida'] == 2


def test_an_absorbed_reading_does_not_undo_the_one_before():
    out, _ = _coherence((1, 'alpha', {'Ee': 'alphā bhavati'}),
                        (2, 'bhavati', {'Ee': '', 'Ce': 'bhavanti gacchati'}),
                        (3, 'gacchati', {'Ce': ''}))
    assert out == [('alpha', {'Ee': 'alphā'}),
                   ('bhavati', {'Ce': 'bhavanti'}),      # Eᵉ reads the base word: no reading
                   ('gacchati', {})]


def test_a_shared_out_word_equal_to_the_base_is_agreement():
    """SN 4.8: Cᵉ prints the title and the opening word as the base does; Eᵉ keeps its omission."""
    from foureditions.alignment import collate as c
    v = c.Variant(1, 'nandatisuttaṃ', {'Ce': 'nandatisuttaṃ evaṃ', 'Ke': 'nandanasuttaṃ'}, {})
    w = c.Variant(2, 'evaṃ', {'Ce': '', 'Ee': ''}, {})
    agree, quiet = {}, {1: {'Ce': 'otro', 'Ke': 'otro'}, 2: {'Ce': 'om.', 'Ee': 'om.'}}
    out = c._with_concord(c._coherence([v, w], {}, agree, quiet, set()),
                          agree, quiet, ['Ce', 'Ee', 'Ke'])
    assert [x.readings for x in out] == [{'Ke': 'nandanasuttaṃ'}, {'Ee': ''}]
    assert [x.concord for x in out] == [('Ce',), ('Ce',)]
    assert 'Ce' not in out[0].quiet and 'Ce' not in out[1].quiet


def test_the_shared_out_words_are_no_longer_told_as_an_omission():
    """The map of silences follows the repair: were the reading taken away later, the note must
    not say that the edition omits a word it prints."""
    from foureditions.alignment import collate as c
    v = c.Variant(1, 'vādantu', {'Ce': 'vadatu dundubhi', 'Ee': 'vadatu dundubhī'}, {})
    w = c.Variant(2, 'dundubhī', {'Ce': '', 'Ee': ''}, {}, page={'Ee': 'Ja VI 580'})
    agree = {}
    quiet = {1: {'Ce': 'otro', 'Ee': 'otro'}, 2: {'Ce': 'om.', 'Ee': 'om.'}}
    c._OTHER_TEXT.clear()
    c._OTHER_TEXT[1, 'Ce'] = (1, 'vadatu dundubhi')
    out = c._with_concord(c._coherence([v, w], {}, agree, quiet, set()),
                          agree, quiet, ['Ce', 'Ee'])
    c._OTHER_TEXT.clear()
    assert [x.readings for x in out] == [{'Ce': 'vadatu', 'Ee': 'vadatu'},
                                         {'Ce': 'dundubhi'}]
    assert [x.quiet for x in out] == [{'Ce': 'otro', 'Ee': 'otro'}, {'Ce': 'otro'}]
    assert [x.concord for x in out] == [(), ('Ee',)]
    assert out[0].other['Ce'] == 'vadatu' and out[1].other == {'Ce': 'dundubhi'}
    assert agree == {2: {'Ee': 'Ja VI 580'}}


@pytest.fixture(params=['c', 'python'])
def join(request):
    """`_join_divisions` by each of its two implementations."""
    from foureditions.alignment import collate as c
    if request.param == 'python':
        return lambda base, witness: str(c._join_divisions_py(base, witness, {}))
    if c._prep_fast is None:
        pytest.skip('prep_fast is not compiled')
    return lambda base, witness: str(c._prep_fast.join_divisions(
        c, base, witness, {}, frozenset(), frozenset()))


@pytest.mark.parametrize('base, witness', [
    ('atha bhagavati pasanno', 'atha bhagavā iti pasanno'),
    ('tena neva hoti', 'tena no iva hoti'),
    ('samaṇāti vuccati', 'samaṇo iti vuccati'),
])
def test_a_vowel_the_junction_cannot_leave_does_not_join(join, base, witness):
    assert join(base, witness) == witness


@pytest.mark.parametrize('base, witness', [
    ('anekapariyāyenāvuso vuttaṃ', 'anekapariyāyena āvuso vuttaṃ'),      # a + ā → ā
    ('ime nābhinandati dhamme', 'ime na abhinandati dhamme'),            # a + a → ā
    ('evaṃ tassuddānaṃ hoti', 'evaṃ tassa uddānaṃ hoti'),                # a + u → u
    ('bhikkhu nopanibajjhate idha', 'bhikkhu na upanibajjhate idha'),    # a + u → o
    ('evaṃ sohaṃ bhante', 'evaṃ so ahaṃ bhante'),                        # o + a → o
    ('evaṃ upadaheyyāti vuttaṃ', 'evaṃ upadaheyya iti vuttaṃ'),          # a + i → ā
    ('evaṃ vuccatāvuso rūpaṃ', 'evaṃ vuccati āvuso rūpaṃ'),              # i + ā → ā
    ('tato satasahassito kappe', 'tato satasahasse ito kappe'),          # e + i → i
    ('idaṃ evamassa vacanaṃ', 'idaṃ evaṃ assa vacanaṃ'),                 # ṃ + a → ma
])
def test_a_vowel_the_junction_leaves_joins_as_before(join, base, witness):
    assert join(base, witness) == base


# ------------------------------------------- each edition collated apart (2026-12-21)
def _notes(base: str, **witnesses) -> list:
    from foureditions.alignment import collate as c
    texts = {e: BEFORE + t + AFTER for e, t in witnesses.items()}
    return [(v.base, v.readings) for v in c.variantes({'vri': BEFORE + base + AFTER, **texts}, {})]


def _apart(entries: dict, base: str) -> list:
    """`_join_apart` over `siglum → [(first, last, reading)]` on the words of `base`."""
    from foureditions.alignment import collate as c
    words = base.split()
    parts = {t: [c.Variant(b, ' '.join(words[a - 1:b]), {t: x}, {}) for a, b, x in es]
             for t, es in entries.items()}
    return [(v.position, v.base, v.readings) for v in c._join_apart(parts, words, {})]


def test_an_edition_reads_the_same_whether_or_not_others_are_collated():
    """What is said of an edition does not depend on which others are there."""
    base = 'yo so sāriputta bhikkhu satthari sagāravo dhammepi so sagāravo'
    se = 'yo so sārīputta satthari sagāravo dhammepi so sagāravo'
    ce = 'yo kho so sāriputta satthari dhammepi so agāravo'
    alone = _notes(base, se=se)
    both = _notes(base, se=se, bjt=ce)
    assert [(b, r['Se']) for b, r in both if 'Se' in r] == [(b, r['Se']) for b, r in alone]


def test_an_omission_inside_a_substitution_is_told():
    """AN 7.70, Sᵉ: `sārīputta` for `sāriputta bhikkhu`."""
    assert _notes('yo so sāriputta bhikkhu satthari', se='yo so sārīputta satthari') == \
        [('sāriputta', {'Se': 'sārīputta'}), ('bhikkhu', {'Se': ''})]


@pytest.mark.parametrize('base, witness', [
    ('tatiyaṃ jhānaṃ', 'tatiyajjhānaṃ'), ('jaḷogiṃ pātuṃ', 'jalogipātuṃ'),
    ('satta sambodhigāmino', 'pattasambodhigāmino'), ('kathaṃ naṃ', 'kathantaṃ')])
def test_two_words_in_one_are_not_an_omission(base, witness):
    assert all('' not in r.values() for _, r in _notes(base, se=witness))


def _rows(*rows) -> list:
    from foureditions.alignment import collate as c
    table = [[c.Text(b.split()) if b else '', c.Text(w.split()) if w else ''] for b, w in rows]
    c._free_omissions(table, 0, ['Be', 'Se'], {})
    c._free_moved_words(table, 0, ['Be', 'Se'], {})
    return [tuple(map(str, r)) for r in table]


def test_a_row_is_split_at_the_words_the_witness_only_spells_otherwise():
    assert _rows(('atthapaccatthike assāsetuṃ', 'atthappaccatthike')) == \
        [('atthapaccatthike', 'atthappaccatthike'), ('assāsetuṃ', '')]
    # Vin VIII.43, Eᵉ: the abbreviated formula does not take `kaṭhinake` with it
    assert _rows(('samuṭṭhānehi samuṭṭhāti kathinake', 's s kaṭhinake')) == \
        [('samuṭṭhānehi samuṭṭhāti', 's s'), ('kathinake', 'kaṭhinake')]
    assert _rows(('kvacani katthaci', 'kvacini kismiñci')) == [('kvacani katthaci', 'kvacini kismiñci')]


def test_no_reading_is_lost_when_the_split_would_misalign_it():
    row = ('gacchati bhikkhu eko', 'gacchatī aññataro bhikkhunī eko')
    assert ' '.join(w for _, w in _rows(row) if w) == row[1]
    row = ('atha kho bhikkhu', 'athā bhikkhū ca bhikkhuniyo')
    assert _rows(row) == [row]


def test_a_word_divided_in_several_is_not_a_misaligned_reading():
    """AN 8.54, Eᵉ."""
    assert _notes('evamevaṃ byagghapajja', pts='evam eva kho byagghapajja') == \
        [('evamevaṃ', {'Ee': 'evam eva kho'})]


def test_a_note_keeps_only_the_words_that_differ():
    from foureditions.alignment import collate as c
    agree, quiet = {}, {p: {'Se': 'otro'} for p in (3, 4, 5)}
    v = c.Variant(5, 'atthaṃ caratīti ca', {'Se': 'atthaṃ caratīti āghātaṃ ca'}, {},
                  address={'Se': {'start': ('9:1', 7), 'end': ('9:1', 10), 'check': 'literal'}})
    out = c._trim_apart(v, 'Se', agree, quiet)
    assert (out.position, out.base, out.readings) == (4, 'caratīti', {'Se': 'caratīti āghātaṃ'})
    assert out.address['Se'] == {'start': ('9:1', 8), 'end': ('9:1', 9), 'check': 'literal'}
    assert sorted(agree) == [3, 5] and quiet[4] == {'Se': 'otro'} and not quiet[3]


def test_a_word_cut_before_its_enclitic_is_paired_whole():
    """AN 2.65-77, Eᵉ: four words for two were dropped as a misaligned reading."""
    assert _rows(('gihisukhañca pabbajitasukhañca', 'gihīsukhañ ca pabbajjāsukhañ ca')) == \
        [('gihisukhañca', 'gihīsukhañ ca'), ('pabbajitasukhañca', 'pabbajjāsukhañ ca')]
    from foureditions.alignment import collate as c
    # `param` is Eᵉ's `paraṃ`, a word of its own in the base
    assert c._rejoined('param maraṇā'.split(), 'paraṃ maraṇā'.split()) == [['param'], ['maraṇā']]


def test_a_longer_reading_with_its_lemma_inside_is_not_misaligned():
    from foureditions.alignment import collate as c
    inside = lambda b, w: c._lemma_inside(b, w.split())
    assert inside('gāmakūṭakoti dutiyavaggo', 'gāmakuṭako cāti dutiyo vaggo')      # SN 19.10, Eᵉ
    assert inside('paccācikkhāmi', 'paccakkhāmi dhammaṃ paccakkhāmi saṅghaṃ paccakkhāmi')
    assert not inside('sappurisataroti pañcamaṃ',                                   # AN 4.205, Eᵉ
                      'sappurisatarañca taṃ suṇātha katamo ca bhikkhave asappuriso')
    assert not inside('dasā teti', 'surāmerayamajjapamādaṭṭhāyī hoti parañ ca')
    assert not inside('vā', 'vā pana so')


def test_the_last_word_before_the_next_sutta_is_kept():
    """SN 36.9 and AN 3.18, Cᵉ."""
    from foureditions.alignment import collate as c
    for lemma, word, after in (('nirodhadhammāti', 'nirodhadhammā', 'phassamūlakasuttaṃ tisso'),
                               ('jigucchitabbanti', 'jigucchitabbaṃ', 'tīhi bhikkhave')):
        rows = [[f'{lemma} navamaṃ', f'{word} {after} ' + ' '.join(f'x{k}' for k in range(30))]]
        c._free_edge(rows, 0, ['Be', 'Ce'])
        assert [r[0] for r in rows] == [lemma, 'navamaṃ'] and rows[0][1] == word


def test_a_long_foreign_reading_leaves_a_passage_in_full_alone():
    """Vin I.16: the overlap left one of the two notes out of the XML."""
    from foureditions.alignment import collate as c
    base = [f'w{k}' for k in range(1, 21)]
    out = c._join_apart({
        'Ee': [c.Variant(20, ' '.join(base), {'Ee': 'x y'}, {})],
        'Ce': [c.Variant(9, 'w9', {'Ce': 'w9 a b'}, {}, complete=('Ce',))]}, base, {})
    spans = sorted((v.position - len(v.base.split()) + 1, v.position) for v in out)
    assert all(a[1] < b[0] for a, b in zip(spans, spans[1:]))
    assert any(v.complete == ('Ce',) and v.readings['Ce'] == 'w9 a b' for v in out)


def test_the_witness_the_common_table_sets_aside_is_not_collated_alone(monkeypatch):
    """Paṭṭh I.3: Eᵉ, set aside before, was said to omit some 10,000 places it abridges."""
    import pytest
    from foureditions.alignment import collate as c
    monkeypatch.setattr(c, 'BLOCK_LIMIT', 200)
    base = ' '.join(f'pada{k}' for k in range(900))
    none = ' '.join(['ca'] * 900)
    tables = dict(c._tables_apart(base, {'Se': base, 'Ce': none}))
    assert max(len(b.split()) for b, _ in tables[('Se',)]) <= 200
    assert ' '.join(segs['Se'] for _, segs in tables[('Se',)]) == base
    assert all(not segs.get('Ce') for _, segs in tables[('Ce',)])
    assert sum(segs['Ce'].skipped for _, segs in tables[('Ce',)] if 'Ce' in segs) == 900
    with pytest.raises(c.TooBigBlock):
        c._tables_apart(base, {'Ce': none})


def test_a_passage_in_full_inside_the_lemma_of_another_is_a_reading_there():
    """Paṭṭh I.3: Eᵉ `sj` for four words, and Cᵉ `ekaṃ saṅkhittaṃ` on the second."""
    from foureditions.alignment import collate as c
    base = 'sahajāte ekaṃ avigate ekaṃ'.split()
    out = c._join_apart({
        'Ee': [c.Variant(4, ' '.join(base), {'Ee': 'sj'}, {})],
        'Ce': [c.Variant(2, 'ekaṃ', {'Ce': 'ekaṃ saṅkhittaṃ'}, {}, complete=('Ce',))]}, base, {})
    assert [(v.position, v.base, v.readings) for v in out] == [
        (4, ' '.join(base), {'Ee': 'sj', 'Ce': 'sahajāte ekaṃ saṅkhittaṃ avigate ekaṃ'})]


def test_two_witnesses_in_full_on_one_lemma_make_one_note():
    """AN 9.29, Sᵉ and Kᵉ: with two notes on one word the XML keeps only one of them."""
    from foureditions.alignment import collate as c
    parts = {t: [c.Variant(2, 'caratīti', {t: 'caratīti āghātaṃ bandhati'}, {}, complete=(t,))]
             for t in ('Se', 'Ke')}
    out = c._join_apart(parts, 'anatthaṃ caratīti'.split(), {})
    assert [(v.position, sorted(v.readings), sorted(v.complete)) for v in out] == \
        [(2, ['Ke', 'Se'], ['Ke', 'Se'])]


def test_a_long_foreign_reading_does_not_swallow_the_other_notes():
    base = ' '.join(f'w{k}' for k in range(1, 21))
    assert _apart({'Ee': [(1, 20, 'x y z')], 'Ce': [(9, 9, 'C')]}, base) == [
        (8, ' '.join(base.split()[:8]), {'Ee': 'x y z'}), (9, 'w9', {'Ce': 'C'})]


def test_a_word_printed_further_on_is_a_reordering():
    """SN 6.6, Sᵉ: `santikā` stands before the verb, not after `bhagavato`."""
    rows = _rows(('bhagavato', 'bhagavato'), ('santikā', ''), ('arahato', 'arahato'),
                 ('gaccheyyāsi', 'santikā gacchasi'))
    assert rows[-2:] == [('', 'santikā'), ('gaccheyyāsi', 'gacchasi')]


def test_an_abbreviated_word_is_not_told_as_an_omission():
    """What `…pe…` covers inside a substitution stays an abbreviation."""
    from foureditions.alignment import collate as c
    base = 'taṃ kho panidaṃ pahātabbanti me bhikkhave pubbe ananussutesu dhammesu pahīnanti me'
    witness = 'taṃ kho panidaṃ pahātabbanti me bhikkhave …pe… pahīṇanti me'
    out = c.variantes({'vri': BEFORE + base + AFTER, 'se': BEFORE + witness + AFTER}, {})
    assert all('Se' in v.abbreviate for v in out if v.readings.get('Se') == '')


def test_a_long_omission_is_cut_at_the_lemma_of_another_edition():
    assert _apart({'Ke': [(1, 5, '')], 'Se': [(3, 3, 'X')]}, 'a b c d e') == \
        [(2, 'a b', {'Ke': ''}), (3, 'c', {'Ke': '', 'Se': 'X'}), (5, 'd e', {'Ke': ''})]


def test_readings_that_overlap_go_in_one_note():
    assert _apart({'Ke': [(1, 2, 'K')], 'Se': [(2, 3, 'S')], 'Ce': [(3, 3, '')]}, 'a b c') == \
        [(3, 'a b c', {'Ke': 'K c', 'Se': 'a S', 'Ce': 'a b'})]


def test_notes_never_share_a_word():
    import random
    rnd = random.Random(3)
    words = [f'w{k}' for k in range(30)]
    for _ in range(300):
        entries = {}
        for t in ('Se', 'Ke', 'Ee', 'Ce'):
            k, es = 1, []
            while k <= 30:
                n = rnd.randint(1, 6)
                if k + n - 1 <= 30 and rnd.random() < .4:
                    es.append((k, k + n - 1, rnd.choice(['', 'x', 'y z'])))
                k += n
            entries[t] = es
        out = _apart(entries, ' '.join(words))
        taken = [p for pos, b, _ in out for p in range(pos - len(b.split()) + 1, pos + 1)]
        assert len(taken) == len(set(taken))
        for t, es in entries.items():           # each edition's text can be read back whole
            expected, got, k, g = [], [], 1, 1
            for a, b, x in es:
                expected += words[k - 1:a - 1] + x.split()
                k = b + 1
            for pos, b, r in out:
                if t in r:
                    got += words[g - 1:pos - len(b.split())] + r[t].split()
                    g = pos + 1
            assert got + words[g - 1:] == expected + words[k - 1:]


# ------------------------------------------- the end of the base text (2026-12-22)
@pytest.mark.parametrize('unit, end', [('AN 3.96', 'Catutthaṃ.'), ('AN 3.143', 'Dasamaṃ.'),
                                       ('AN 3.97', 'Pañcamaṃ.')])
def test_a_range_row_does_not_hide_the_next_title(unit, end):
    from foureditions.alignment import collate as c
    units = c._units()
    text = ' '.join(x.text for x in c._vri_span(units, c.locate(units, unit)))
    assert text.split()[-1] == end


# ── docs/PLAN-omisiones.md, phase 2 (2026-12-22)
def test_the_rest_of_a_long_reading_is_not_told_as_an_omission():
    """Vin II.133: Eᵉ, set beside the rule before, was said to omit words it prints."""
    from foureditions.alignment import collate as c
    units = c._units()
    _, vs, _, report = c.aparato(units, c.locate(units, 'Vin II.133'))
    omitted = [v.base for v in vs if v.readings.get('Ee') == '' and v.silent('Ee') == 'om.']
    assert not [b for b in omitted if b in ('na', 'pādukāruḷhassa') or b.startswith('agilānassa dhammo')]
    assert report['lectura larga sobre notas de otros, a su principio']


def _filled(parts: dict, base: str, agree: dict) -> dict:
    from foureditions.alignment import collate as c
    words = base.split()
    vs = {t: [c.Variant(b, ' '.join(words[a - 1:b]), {t: x}, {}, (t,) if short else ())
              for a, b, x, short in es] for t, es in parts.items()}
    v, = c._join_apart(vs, words, {}, (), agree)
    return v.readings, v.filled


def test_the_words_of_the_base_put_in_a_reading_are_told():
    """SN 47.43: Sᵉ prints no title; AN 5.37: Cᵉ has the closing number, Sᵉ here does not."""
    base = 'maggasuttaṃ sāvatthinidānaṃ'
    parts = {'Ee': [(1, 2, 'maggo sāvatthi', False)], 'Se': [(2, 2, 'sāvatthīnidānaṃ', False)]}
    readings, filled = _filled(parts, base, {})
    assert readings['Se'] == 'maggasuttaṃ sāvatthīnidānaṃ' and filled == {'Se': (1, 0)}
    assert _filled(parts, base, {1: {'Se': None}})[1] is None      # an edition that has the title
    end = {'Ee': [(1, 2, 'yatthupapajjatī ti', False)], 'Ce': [(1, 1, 'yatthupapajjatīti', False)]}
    assert _filled(end, 'yatthūpapajjatīti sattamaṃ', {})[1] == {'Ce': (0, 1)}
    assert _filled(end, 'yatthūpapajjatīti sattamaṃ', {2: {'Ce': None}})[1] is None


def test_the_words_put_in_a_joined_reading_keep_the_spelling_of_the_edition(monkeypatch):
    """SN 46.14, Sᵉ «sāyaṇhasamayaṃ paṭasallānā», cited with «sāyanhasamayaṃ» (2026-12-23)."""
    from foureditions.alignment import collate as c
    base = 'sāyanhasamayaṃ paṭisallānā'
    parts = {'Ee': [(1, 2, 'sāyaṇhasamayam paṭisallāṇā', False)], 'Se': [(2, 2, 'paṭasallānā', False)]}
    monkeypatch.setattr(c, '_OTHER_TEXT', {(1, 'Se'): (1, 'sāyaṇhasamayaṃ')})
    assert _filled(parts, base, {}) == \
        ({'Ee': 'sāyaṇhasamayam paṭisallāṇā', 'Se': 'sāyaṇhasamayaṃ paṭasallānā'}, None)
    # text that is not that word does not come back
    monkeypatch.setattr(c, '_OTHER_TEXT', {(1, 'Se'): (1, 'pubbaṇhasamayaṃ')})
    assert _filled(parts, base, {})[0]['Se'] == 'sāyanhasamayaṃ paṭasallānā'
    monkeypatch.setattr(c, '_OTHER_TEXT', {(1, 'Se'): (1, 'atha sāyaṇhasamayaṃ')})
    assert _filled(parts, base, {})[0]['Se'] == 'sāyanhasamayaṃ paṭasallānā'
    # an insertion stays one: Ja 340, Eᵉ «inserts ti»
    monkeypatch.setattr(c, '_OTHER_TEXT', {(1, 'Ee'): (1, 'saññamantassa')})
    parts = {'Ce': [(1, 2, 'saññamantassa bhogo', False)], 'Ee': [(2, 2, 'bhogā ti', False)]}
    assert _filled(parts, 'saṃyamantassa bhogā', {})[0]['Ee'] == 'saṃyamantassa bhogā ti'


@pytest.mark.parametrize('uid, sig, position, reading', [
    ('SN 46.14', 'Se', 24, 'sāyaṇhasamayaṃ paṭasallānā'),
    ('SN 22.123', 'Ke', 24, 'mahākoṭṭhito sāyaṇhasamayaṃ paṭisallānā vuṭṭhito yenāyasmā sārīputto '
                            'tenupasaṅkami upasaṅkamitvā')])
def test_a_joined_reading_in_the_corpus_has_the_spelling_of_the_edition(uid, sig, position, reading):
    from foureditions.alignment import collate as c
    units = c._units()
    _, vs, _, _ = c.aparato(units, c.locate(units, uid))
    assert [v.readings[sig] for v in vs if v.position == position and sig in v.readings] == [reading]


def test_the_words_put_in_are_still_told_when_the_note_is_joined_with_the_mahasangiti():
    """AN 7.64: Cᵉ has no «ekādasamaṃ», and Mᵉ has a note on that word."""
    from foureditions.alignment import collate as c
    from foureditions.rendering import tex
    wide = c.Variant(2, 'anāsavāti ekādasamaṃ', {'Ce': 'anāsavā ekādasamaṃ'}, {}, filled={'Ce': (0, 1)})
    ms = c.Variant(2, 'ekādasamaṃ', {'Ms': 'ekādasamaṃ vaggo'}, {})
    out = tex._merge([(0, 1, wide), (1, 1, ms)], ['anāsavāti', 'ekādasamaṃ'])
    assert out.filled == {'Ce': (0, 1)} and out.readings['Ce'] == 'anāsavā ekādasamaṃ'
    longer = c.Variant(3, 'ekādasamaṃ vaggo', {'Ms': 'x'}, {})     # another span: not kept
    assert tex._merge([(0, 1, wide), (1, 2, longer)], ['anāsavāti', 'ekādasamaṃ', 'vaggo']).filled is None


@pytest.mark.parametrize('short, said', [(False, 'om.'), (True, 'abbr.')])
def test_a_silence_beside_words_of_the_base_keeps_what_it_was(short, said):
    parts = {'Ee': [(1, 2, 'x y', False)], 'Se': [(2, 2, '', short)]}
    assert _filled(parts, 'w1 w2', {}) == ({'Ee': 'x y', 'Se': 'w1'}, {'Se': (1, 0, said)})


def test_the_absorbed_word_must_be_beside_the_reading():
    away = _coherence((10, 'vā', {'Ee': 'vā ca'}), (60, 'ca', {'Ee': ''}))
    assert away == ([('vā', {'Ee': 'vā ca'}), ('ca', {'Ee': ''})], {})
    beside, report = _coherence((10, 'vā', {'Ee': 'vā ca'}), (11, 'ca', {'Ee': ''}))
    assert beside == [('vā', {}), ('ca', {})] and report['coherencia: lectura repartida'] == 1
    # DN 27, Sᵉ and Kᵉ: `kho vāseṭṭhā te` for `kho te vāseṭṭha`
    moved, _ = _coherence((10, 'kho', {'Se': 'kho vāseṭṭhā'}), (12, 'vāseṭṭha', {'Se': ''}))
    assert moved == [('kho', {}), ('vāseṭṭha', {'Se': 'vāseṭṭhā'})]


def test_a_silence_partly_abbreviated_is_said_alike_in_the_note_and_in_the_map():
    from foureditions.alignment import collate as c
    parts = {'Ee': [c.Variant(2, 'w2', {'Ee': ''}, {}, ('Ee',)), c.Variant(3, 'w3', {'Ee': ''}, {})],
             'Se': [c.Variant(3, 'w2 w3', {'Se': 'x y'}, {})]}
    quiet = {2: {'Ee': 'abbr.', 'Se': 'otro'}, 3: {'Ee': 'om.', 'Se': 'otro'}}
    v, = c._with_concord(c._join_apart(parts, 'w1 w2 w3 w4'.split(), {}), {}, quiet, ['Ee', 'Se'])
    assert (v.base, v.readings) == ('w2 w3', {'Ee': '', 'Se': 'x y'})
    assert v.silent('Ee') == v.quiet['Ee'] == 'abbr.'


def test_no_omission_is_told_where_the_map_has_text_of_the_witness():
    from foureditions.alignment import collate as c
    report = {}
    vs = [c.Variant(1, 'w1', {'Ee': '', 'Se': ''}, {}), c.Variant(2, 'w2', {'Ee': ''}, {}),
          c.Variant(3, 'w3', {'Ee': ''}, {}, ('Ee',))]
    quiet = {1: {'Ee': 'otro', 'Se': 'om.'}, 2: {'Ee': 'otro'}, 3: {'Ee': 'otro'}}
    out = c._with_concord(vs, {}, quiet, ['Ee', 'Se'], report)
    assert [(v.base, v.readings, v.quiet['Ee']) for v in out] == \
        [('w1', {'Se': ''}, 'otro'), ('w3', {'Ee': ''}, 'abbr.')]
    assert report == {'omisión contra el mapa, sin afirmar': {'Ee': 2}}


@pytest.mark.parametrize('uid, sig, at', [
    ('SN 55.19', 'Ee', {24: '', 45: '', 84: ''}),
    ('AN 9.26', 'Ce', {31: 'cittaṃ paricitaṃ', 47: 'atha kho', 67: 'cittaṃ paricitaṃ'})])
def test_what_was_set_by_hand_reaches_the_note(uid, sig, at):
    """The rest of a long reading carried these hand readings, and the control against the map took
    the silences away after they were set."""
    from foureditions.alignment import collate as c
    units = c._units()
    _, vs, _, _ = c.aparato(units, c.locate(units, uid))
    said = {v.position: v.readings[sig] for v in vs if sig in v.readings}
    assert {k: said.get(k) for k in at} == at


def test_the_report_names_an_end_the_witness_does_not_reach():
    from foureditions.alignment import collate as c
    tail = ' idamavoca bhagavā attamanā te bhikkhū bhagavato bhāsitaṃ abhinandunti'
    for lost, told in ((tail, {'Se': 8}), (' '.join(tail.split()[-2:]), None)):
        base, report = BEFORE + 'khemo maggo' + AFTER + ' ' + lost.strip(), {}
        vs = c.variantes({'vri': base, 'se': BEFORE + 'khemo maggo' + AFTER}, report)
        assert not vs and report.get('final sin alcanzar') == told
