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
    # the change is told whole (`left_out`, 2026-12-27): neither word is an omission
    assert [x['Se'] for x in quiet.values()] == ['otro', 'otro']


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


def _questions(n, first=0):
    """Questions each found once, made of words that all come back, as in the Yamaka."""
    return ' '.join(f'yassa mula{k % 12} anuseti tassa phala{k // 12} anusetiti amanta'
                    for k in range(first, first + n))


@pytest.mark.parametrize('compiled', [True, False])
def test_a_title_in_another_section_is_not_an_anchor(monkeypatch, compiled):
    """Yam I.7, Mᵉ: a title found once in each text, in two sections, cut 4,600 words away."""
    from foureditions.alignment import collate as c
    monkeypatch.setattr(c, 'PREP_IN_C', compiled)
    first, second = _questions(70), _questions(70, 70)
    base, witness = f'{first} anusayavara {second}', f'anusayavara {first} {second}'
    monkeypatch.setattr(c, 'CROSSED_ANCHORS_OUT', False)
    assert max(abs(len(text.split()) - len(segs['Ms'].split()))
               for text, segs in c._blocks_by_anchors(base, {'Ms': witness})) > 400
    monkeypatch.setattr(c, 'CROSSED_ANCHORS_OUT', True)
    for text, segs in c._blocks_by_anchors(base, {'Ms': witness}):
        assert abs(len(text.split()) - len(segs['Ms'].split())) <= 1


def test_many_single_words_in_a_row_stay_against_one_repeated_verse():
    """Vv 33, Cᵉ: the things given are right; the verse they cross is another copy."""
    from foureditions.alignment import collate as c
    verse = ' '.join(f'pada{k}' for k in range(12))
    things = [f'dana{k}' for k in range(20)]
    base = f"{verse} {' ahamadasim '.join(things)}".split()
    witness = f"{' aham adasim '.join(things)} {verse}".split()
    pairs = [(base.index(w), witness.index(w)) for w in things]
    assert c._uncrossed(base, witness, pairs) == pairs
    assert c._uncrossed(base, witness, pairs[:1]) == []


def test_a_long_span_is_cut_inside_its_long_passages(monkeypatch):
    """Yam II.5, Kᵉ: a question written out apart moved the next ones by a paragraph."""
    from foureditions.alignment import collate as c
    monkeypatch.setattr(c, 'LONG_SPAN', 300)
    monkeypatch.setattr(c, 'WORDS_PER_BLOCK', 100)
    base = _questions(100)
    extra = ' '.join(['yassa mula5 anuseti'] * 20)
    witness = f'{_questions(50)} {extra} {_questions(50, 50)}'
    pieces = c._long_spans_cut([(base, {'Ke': c.Text(witness.split())})])
    assert len(pieces) > 3
    assert ' '.join(b for b, _ in pieces) == base
    assert ' '.join(s['Ke'] for _, s in pieces) == witness
    assert sum(len(b.split()) != len(s['Ke'].split()) for b, s in pieces) == 1
    monkeypatch.setattr(c, 'LONG_SPAN', 0)
    assert len(c._long_spans_cut([(base, {'Ke': witness})])) == 1


def test_a_witness_set_aside_is_collated_where_it_prints_the_text(monkeypatch):
    """Paṭṭh I.3: Kᵉ, set aside with Eᵉ, prints the text; Eᵉ abridges it and stays out."""
    from foureditions.alignment import collate as c
    monkeypatch.setattr(c, 'LONG_SPAN', 400)
    monkeypatch.setattr(c, 'WORDS_PER_BLOCK', 100)
    head, body = 'evam me sutam', _questions(100)
    parts = body.split()

    def aside(siglum, words):
        first, second = c._Uncollated(''), c._Uncollated('')
        first.skipped = len(words)
        return [(head, {siglum: head}), (' '.join(parts[:350]), {siglum: first}),
                (' '.join(parts[350:]), {siglum: second})], c.Text(head.split() + words)

    chunks, text = aside('Ke', parts)
    out = c._set_aside_by_passages(chunks, 'Ke', text)
    assert not any(isinstance(t['Ke'], c._Uncollated) for _, t in out)
    assert all(b == t['Ke'] for b, t in out)
    assert ' '.join(b for b, _ in out) == f'{head} {body}'
    chunks, text = aside('Ee', parts[:70])
    assert c._set_aside_by_passages(chunks, 'Ee', text) == chunks
    monkeypatch.setattr(c, 'LONG_SPAN', 0)
    chunks, text = aside('Ke', parts)
    assert c._set_aside_by_passages(chunks, 'Ke', text) == chunks


def test_a_passage_in_full_inside_the_lemma_of_another_is_a_reading_there():
    """Paṭṭh I.3: Eᵉ `sj` for four words, and Cᵉ `ekaṃ saṅkhittaṃ` on the second."""
    from foureditions.alignment import collate as c
    base = 'sahajāte ekaṃ avigate ekaṃ'.split()
    out = c._join_apart({
        'Ee': [c.Variant(4, ' '.join(base), {'Ee': 'sj'}, {})],
        'Ce': [c.Variant(2, 'ekaṃ', {'Ce': 'ekaṃ saṅkhittaṃ'}, {}, complete=('Ce',))]}, base, {})
    assert [(v.position, v.base, v.readings) for v in out] == [
        (4, ' '.join(base), {'Ee': 'sj', 'Ce': 'sahajāte ekaṃ saṅkhittaṃ avigate ekaṃ'})]


def test_the_text_a_witness_has_over_the_base_is_counted_by_edition():
    """docs/PLAN-peyyalas-ce.md, S10: Cᵉ writes the passage in full, Sᵉ abbreviates it too, and
    Eᵉ writes part of it before its own mark; the totals are the sum of the editions."""
    from foureditions.alignment import collate as c
    start = BEFORE + 'cakkhuṃ aniccaṃ sotaṃ'
    whole, end = ' aniccaṃ dukkhaṃ vipariṇāmadhammaṃ', ' mano niccaṃ' + AFTER
    report = {}
    vs = c.variantes({'vri': start + '…pe…' + end, 'bjt': start + whole + end,
                      'se': start + ' …pe…' + end,
                      'pts': start + ' aniccaṃ dukkhaṃ …pe…' + end}, report)
    assert [(set(v.complete), v.partial) for v in vs if v.complete] == [({'Ce', 'Ee'}, ('Ee',))]
    assert report[c.BY_EDITION] == {
        'Ce|escrito entero donde la base abrevia': 1,
        'Ee|escrito en parte donde la base abrevia': 1}
    for key in c.COUNTED_BY_EDITION:
        assert report.get(key, 0) == sum(
            n for k, n in report[c.BY_EDITION].items() if k.split('|', 1)[1] == key)


PHRASE = 'puna caparaṃ bhikkhu seyyathāpi passeyya sarīraṃ sivathikāya chaḍḍitaṃ aṭṭhikasaṅkhalikaṃ '


def _aligned_again(first_copy: str) -> tuple:
    """The rows CollateX gives where Cᵉ prints the phrase twice and the base is paired with the
    second (MN 10); the base's mark goes after its 16th word, «nhārusambandhaṃ»."""
    from foureditions.alignment import collate as c
    rows = [[c.Text(x.split()), c.Text(y.split()) if y else ''] for x, y in (
        ('dīpīhi vā khajjamānaṃ siṅgālehi vā', first_copy), (PHRASE, PHRASE),
        ('samaṃsalohitaṃ nhārusambandhaṃ aṭṭhikasaṅkhalikaṃ', ''),
        ('nimaṃsalohitaṃ aṭṭhikāni disā', 'nimaṃsalohitaṃ aṭṭhikāni disā'))]
    report = {}
    c._repeated_after_mark(rows, 0, ['Be', 'Ce'], 0, {5 + len(PHRASE.split()) + 2}, report)
    return [(str(x), str(y)) for x, y in rows], report


def test_a_phrase_repeated_after_a_mark_does_not_leave_its_words_absent():
    """docs/PLAN-peyyalas-ce.md, S7: the words before the mark are there, in another spelling."""
    rows, report = _aligned_again(PHRASE + 'samaṃsalohitaṃ nahārusambandhaṃ so imameva kāyaṃ')
    assert report == {'frase repetida tras la marca, alineada de nuevo': 1}
    assert rows == [
        ('dīpīhi vā khajjamānaṃ siṅgālehi vā', ''), (PHRASE + 'samaṃsalohitaṃ',) * 2,
        ('nhārusambandhaṃ', 'nahārusambandhaṃ'),
        ('', 'so imameva kāyaṃ ' + PHRASE.rsplit(' ', 2)[0]),
        ('aṭṭhikasaṅkhalikaṃ',) * 2, ('nimaṃsalohitaṃ aṭṭhikāni disā',) * 2]


def test_an_absence_at_a_mark_stays_when_the_words_are_not_there():
    rows, report = _aligned_again(PHRASE + 'so imameva kāyaṃ upasaṃharati')
    assert not report and rows[2] == ('samaṃsalohitaṃ nhārusambandhaṃ aṭṭhikasaṅkhalikaṃ', '')


def _over_a_mark(rest: str):
    """The base abbreviates after «nhārusambandhaṃ»; the witness writes on."""
    from foureditions.alignment import collate as c
    end = 'nimaṃsalohitaṃ aṭṭhikāni disā' + AFTER
    vs = c.variantes({
        'vri': BEFORE + PHRASE + 'samaṃsalohitaṃ nhārusambandhaṃ…pe… aṭṭhikasaṅkhalikaṃ ' + end,
        'bjt': BEFORE + PHRASE + 'samaṃsalohitaṃ nahārusambandhaṃ ' + rest + PHRASE + end}, {})
    return next(v for v in vs if v.base == 'nhārusambandhaṃ')


def test_a_passage_after_the_marked_word_in_another_spelling_is_in_full():
    note = _over_a_mark('so imameva kāyaṃ upasaṃharati ')
    assert note.readings['Ce'] == 'nahārusambandhaṃ' and not note.complete
    assert note.unfolded['Ce']['reading'].startswith('nahārusambandhaṃ so imameva kāyaṃ')
    assert not note.unfolded['Ce']['partial'] and note.unfolded['Ce']['extent']['words'] > 3


def test_a_marked_word_in_another_spelling_is_a_reading_apart_from_its_passage(monkeypatch):
    """AN 7.49, Eᵉ Sᵉ Kᵉ «paṭilīyati paṭikuṭati…» (docs/PLAN-peyyalas-ce.md, phase 6)."""
    from foureditions.alignment import collate as c
    text = 'so imameva kāyaṃ upasaṃharati '
    note = _over_a_mark(text)
    assert c.written_out(note)['Ce'][0] == note.unfolded['Ce']['reading']
    monkeypatch.setattr(c, 'HEAD_WORD_APART', False)
    whole = _over_a_mark(text)
    assert whole.complete == ('Ce',) and not whole.unfolded
    assert c.written_out(whole) == c.written_out(note)
    same = c.Variant(1, 'patilīyati', {'Ce': 'patilīyati patikuṭati'}, {}, complete=('Ce',))
    other = c.Variant(1, 'sāvatthinidānaṃ', {'Ee': 'ekaṃ samayaṃ'}, {}, complete=('Ee',))
    assert c._head_word_apart([same, other], {}) == [same, other]


def test_a_passage_with_the_witness_own_mark_is_in_full_in_part(monkeypatch):
    """MN 10, Cᵉ «… viharati -pe- evampi …» (docs/PLAN-peyyalas-ce.md, 2b)."""
    from foureditions.alignment import collate as c
    text = 'so imameva kāyaṃ …pe… upasaṃharati '
    note = _over_a_mark(text)
    assert note.unfolded['Ce']['reading'].startswith('nahārusambandhaṃ so imameva kāyaṃ')
    assert note.unfolded['Ce']['partial'] and not note.complete and not note.partial
    assert not _over_a_mark('so imameva kāyaṃ upasaṃharati ').unfolded['Ce']['partial']
    monkeypatch.setattr(c, 'WRITTEN_IN_PART', False)
    note = _over_a_mark(text)
    assert note.readings['Ce'] == 'nahārusambandhaṃ' and not c.written_out(note)


def test_a_passage_after_the_witness_own_mark_at_the_same_place_is_not_said():
    note = _over_a_mark('…pe… so imameva kāyaṃ upasaṃharati ')
    assert note.readings['Ce'] == 'nahārusambandhaṃ' and not note.complete and not note.unfolded


def test_the_marks_of_a_passage_are_counted_from_its_first_word():
    from foureditions.alignment import collate as c
    own = lambda text: c._own_marks([c._SENTINEL if w == '-' else w for w in text.split()],   # noqa: E731
                                    'eko dve'.split(), 'tayo cattāro'.split())
    assert own('eko dve tayo cattāro pañca') == []
    assert own('eko dve tayo - cattāro - pañca') == [1, 2]
    assert own('eko dve - tayo cattāro') == [0]
    assert own('eko tayo cattāro') is None
    assert own('eko dve tayo cattāro eko dve tayo - cattāro') is None       # two places, two answers


def _to_the_mark(rows: list, marks: set) -> tuple:
    from foureditions.alignment import collate as c
    rows, report = [[c.Text(x.split()) if x else '' for x in r] for r in rows], {}
    c._moved_to_mark(rows, 0, ['Be', 'Ce'], 0, False, False, marks, report)
    return [tuple(str(x) for x in r) for r in rows], report


START = ('eko dve tayo cattāro', 'eko dve tayo cattāro')


def test_a_passage_a_few_words_from_the_mark_is_taken_to_it():
    """DN 5: VRI «ñāṇadassanāya cittaṃ abhinīharati…pe… ayampi», Cᵉ with that phrase twice."""
    moved = [START, ('cittaṃ', 'cittaṃ'), ('abhinīharati', 'abhinīharati')]
    end = ('ayampi kho brāhmaṇa', 'ayampi kho brāhmaṇa')
    rows, report = _to_the_mark([START, ('', 'cittaṃ abhinīharati so evaṃ pajānāti'),
                                 ('cittaṃ abhinīharati', 'cittaṃ abhinīharati'), end], {6})
    assert rows == [*moved, ('', 'so evaṃ pajānāti cittaṃ abhinīharati'), end]
    assert report == {'pasaje llevado a la marca de al lado': 1}
    # the other way: the passage was left after the words that follow the mark
    rows, _ = _to_the_mark([START, end, ('', 'so evaṃ ayampi kho brāhmaṇa'), START], {4})
    assert rows == [START, ('', 'ayampi kho brāhmaṇa so evaṃ'),
                    ('ayampi', 'ayampi'), ('kho', 'kho'), ('brāhmaṇa', 'brāhmaṇa'), START]


def test_a_passage_is_not_taken_over_words_that_differ_nor_between_two_marks():
    end = ('ayampi kho brāhmaṇa', 'ayampi kho brāhmaṇa')
    near = ('', 'so evaṃ pajānāti')
    for rows, marks in (([START, near, ('cittaṃ', 'cittaṃ'), end], {5}),
                        ([START, ('', 'cittaṃ so evaṃ'), ('cittaṃ', 'cittañca'), end], {5}),
                        ([START, ('', 'cittaṃ cittaṃ so'), ('cittaṃ cittaṃ', 'cittaṃ cittaṃ'), end],
                         {5, 6})):
        assert _to_the_mark(rows, marks)[0] == rows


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
    # a silence may be told in one note with the words around it (2026-12-27, SN 55.19)
    silent = {p for v in vs if v.readings.get(sig) == ''
              for p in range(v.position - len(v.base.split()) + 1, v.position + 1)}
    assert {k: '' if x == '' and k in silent else said.get(k) for k, x in at.items()} == at


def test_the_report_names_an_end_the_witness_does_not_reach():
    from foureditions.alignment import collate as c
    tail = ' idamavoca bhagavā attamanā te bhikkhū bhagavato bhāsitaṃ abhinandunti'
    for lost, told in ((tail, {'Se': 8}), (' '.join(tail.split()[-2:]), None)):
        base, report = BEFORE + 'khemo maggo' + AFTER + ' ' + lost.strip(), {}
        vs = c.variantes({'vri': base, 'se': BEFORE + 'khemo maggo' + AFTER}, report)
        assert not vs and report.get('final sin alcanzar') == told


def test_a_passage_written_out_says_how_much_and_where():
    """docs/PLAN-peyyalas-ce.md, 3a: words without the marked one, pages, marks of its own."""
    from foureditions.alignment import collate as c
    words = [c.Word(w, ((ref, n),)) for w, ref, n in (
        ('hoti', 'dn-1:266', 9), ('so', 'dn-1:266', 10), ('evaṃ', 'dn-1:267', 1),
        ('pajānāti', 'dn-1:268', 1))]
    assert c._extent('hoti', c.Text(words), 0) == {'words': 3, 'from': 'dn-1:266', 'to': 'dn-1:268'}
    assert c._extent('hoti', c.Text(words), 2)['marks'] == 2
    assert c._extent('hoti', c.Text(['hoti', c.Word('so', ()), words[3]]), 0) == \
        {'words': 2, 'to': 'dn-1:268'}                              # no origin: no page, not a guess
    note = _over_a_mark('so imameva kāyaṃ …pe… upasaṃharati ')
    reading, partial, extent = c.written_out(note)['Ce']
    assert partial and (extent['words'], extent['marks']) == (len(reading.split()) - 1, 1)
    assert 'marks' not in _over_a_mark('so imameva kāyaṃ upasaṃharati ').unfolded['Ce']['extent']


def test_the_extent_follows_its_witness_when_notes_are_joined():
    from foureditions.alignment import collate as c
    parts = {t: [c.Variant(2, 'caratīti', {t: 'caratīti āghātaṃ bandhati'}, {}, complete=(t,),
                           extent={t: {'words': 2, 'from': t}})] for t in ('Se', 'Ke')}
    (note,) = c._join_apart(parts, 'anatthaṃ caratīti'.split(), {})
    assert {t: x['from'] for t, x in note.extent.items()} == {'Se': 'Se', 'Ke': 'Ke'}


VITTHARE = 'yathā rūpakkhandhe vitthāro evaṃ upari cattāro khandhā vitthāretabbā'


@pytest.mark.parametrize('base, text, out', [
    # Cᵉ alone declares: a mark
    ('vedanaṃ attato samanupassati saññaṃ', f'vedanaṃ attato samanupassati. ({VITTHARE}.) saññaṃ',
     'vedanaṃ attato samanupassati.  …pe…  saññaṃ'),
    # beside a mark of its own: one abbreviation, not two
    ('āpajjitvā sāmaṇero hoti ummattako', f'āpajjitvā sāmaṇero hoti. ({VITTHARE}) -…pe…- ummattako',
     'āpajjitvā sāmaṇero hoti.   -…pe…- ummattako'),
    # the VRI declares there too, in other words (DN 4): text, as before
    ('sammāsambuddho yathā anucchedesu tathā vitthāretabbaṃ evaṃ kho brāhmaṇa',
     'sammāsambuddho (yathā sāmaññaphale evaṃ vitthāretabbaṃ.) evaṃ kho brāhmaṇa', None),
    # the VRI declares four words further on, of another case (Vin VI.83): a mark
    ('āpajjitvā sāmaṇero hoti ummattako hoti khittacitto hoti (yathā heṭṭhā tathā vitthāretabbaṃ) vedanāṭṭo hoti tassa honti',
     'āpajjitvā sāmaṇero hoti. (yathāpubbe tathā vitthāretabbaṃ) ummattako hoti khittacitto hoti vedanaṭṭo hoti tassa honti',
     'āpajjitvā sāmaṇero hoti.  …pe…  ummattako hoti khittacitto hoti vedanaṭṭo hoti tassa honti'),
    # and there in the same words, after the same word
    ('jhānā bhāvetabbāti vitthāretabbaṃ dasamaṃ', 'oghā bhāvetabbāti (vitthāretabbaṃ) suttaṃ', None),
    # «saṅkhitta», and the word outside brackets: not in the step
    ('ekaṃ dve tīṇi', 'ekaṃ (saṅkhittaṃ) dve tīṇi', None),
    ('ekaṃ dve tīṇi', 'ekaṃ evaṃ vitthāretabbaṃ dve tīṇi', None),
])
def test_a_declaration_in_brackets_is_a_mark_where_the_base_has_none(base, text, out):
    from foureditions.alignment import collate as c
    report = {}
    assert c._declared(base, text, report) == (text if out is None else out)
    assert ('declaración de Cᵉ tomada por marca' in report) == (out is not None)


@pytest.mark.parametrize('uid, stays', [('SN 22.81', False), ('Vin VI.83', False), ('DN 4', True),
                                        ('AN 9.74', True)])
def test_the_declarations_of_the_corpus(uid, stays):
    from foureditions.alignment import collate as c
    U = c._units()
    assert ('vitthāretabb' in c.texts(U, c.locate(U, uid), {})['bjt']) is stays


def test_the_patthana_keeps_its_declarations(monkeypatch):
    """Jorge, 2026-12-23: the step is not for the Paṭṭhāna."""
    from foureditions.alignment import collate as c
    asked = []
    monkeypatch.setattr(c, '_declared', lambda base, text, report: asked.append(1) or text)
    U = c._units()
    c.texts(U, c.locate(U, 'Paṭṭh VI.11'), {})
    assert not asked
    c.texts(U, c.locate(U, 'SN 22.81'), {})
    assert asked


WHOLE = 'dhammo santuṭṭhassa nāyaṃ asantuṭṭhassa pavivittassa āraddhavīriyassa nāyaṃ kusītassa samāhitassa'


@pytest.mark.parametrize('here, partial', [
    (WHOLE, False),
    (f'{WHOLE} …pe…', True),
    (WHOLE.replace('kusītassa ', 'kusītassa …pe… '), True)])
def test_a_passage_with_its_own_mark_is_not_whole_though_it_is_written_whole_elsewhere(
        here, partial, monkeypatch):
    """docs/PLAN-peyyalas-ce.md, phase 4: the same words, whole further on, made it `in full`."""
    from foureditions.alignment import collate as c
    base = f'{BEFORE}appicchassāyaṃ bhikkhave…pe… iti kho panetaṃ vuttaṃ kiñcetaṃ paṭicca vuttaṃ' + AFTER
    ce = (f'{BEFORE}appicchassāyaṃ bhikkhave {here} iti kho panetaṃ vuttaṃ kiñcetaṃ paṭicca vuttaṃ'
          f'{AFTER} appicchassāyaṃ bhikkhave {WHOLE}')

    def said():
        return [(v.complete, v.partial) for v in c.variantes({'vri': base, 'bjt': ce}, {}, None)
                if v.complete]
    assert said() == [(('Ce',), ('Ce',) if partial else ())]
    monkeypatch.setattr(c, 'MARKED_IS_NOT_WHOLE', False)
    assert said() == [(('Ce',), ())]


ROUND = 'puna caparaṃ bhikkhu {0} upasampajja viharati ayaṃ vuccati {0} ti'


def _table(base, witness, monkeypatch, on=True):
    """`{lemma: reading}` of the rows that differ, of the table of the two."""
    from foureditions.alignment import collate as c
    monkeypatch.setattr(c, 'PAIRED_AGAIN', on)
    witnesses, rows = c._aligned(base, {'Ce': c.Text(witness.split())})
    jb = witnesses.index('Be')
    for j, text in ((jb, base), (1 - jb, witness)):      # no word is lost nor moved
        assert ' '.join(str(r[j]) for r in rows if r[j]) == text
    return [(str(r[jb]), str(r[1 - jb])) for r in rows if r[0] != r[1]]


#: SN 46.54: Cᵉ writes «paṭikkūla», but once as the VRI does, and one clause too soon
CLAUSES = ('sace ākaṅkhati appaṭikūle paṭikūlasaññī vihareyyanti paṭikūlasaññī tattha viharati '
           'sace ākaṅkhati paṭikūle appaṭikūlasaññī vihareyyanti appaṭikūlasaññī tattha viharati '
           'sace ākaṅkhati appaṭikūle ca paṭikūle ca paṭikūlasaññī vihareyyanti paṭikūlasaññī tattha viharati')


def test_a_clause_that_slipped_is_paired_again(monkeypatch):
    witness = CLAUSES.replace('paṭikūl', 'paṭikkūl')
    head, _, tail = witness.partition('paṭikkūlasaññī tattha')
    witness = f'{head}paṭikūlasaññī tattha{tail}'
    for lemma, reading in _table(CLAUSES, witness, monkeypatch):
        assert reading == lemma.replace('paṭikūl', 'paṭikkūl')


def test_only_the_stretch_that_slipped_changes():
    """The rows before and after are the same objects: later steps know them by identity."""
    from foureditions.alignment import collate as c
    row = lambda b, w: [c.Text(b.split()) if b else '', c.Text(w.split()) if w else '']
    rows = [row('evaṃ me sutaṃ', 'evaṃ me sutaṃ'),
            row('ye etarahi passanti te', 'ye anāgate dakkhinti te bhavissanti'),
            row('', 'ye etarahi passanti te'), row('sukhaṃ seti', 'sukhaṃ seti')]
    out = c._paired_again(rows, 0)
    assert out[0] is rows[0] and out[-1] is rows[-1]
    assert [(str(b), str(w)) for b, w in out[1:-1]] == [
        ('', 'ye anāgate dakkhinti te bhavissanti'), ('ye etarahi passanti te', 'ye etarahi passanti te')]


def test_a_silence_that_only_moves_among_equal_passages_stays(monkeypatch):
    rounds = [ROUND.format(x) for x in ('paṭhamaṃ', 'dutiyaṃ', 'tatiyaṃ', 'catutthaṃ')]
    base, witness = ' '.join(rounds), ' '.join((rounds[0], rounds[3]))
    assert _table(base, witness, monkeypatch) == _table(base, witness, monkeypatch, on=False)


@pytest.mark.parametrize('on', [True, False])
def test_an_omission_the_text_disproves_is_paired_again(on, monkeypatch):
    """Nidd I 15: «haṭabhakkho» told as omitted, and put against the next word."""
    from foureditions.alignment import collate as c
    monkeypatch.setattr(c, 'DISPROVED_BY_COUNT', on)
    row = lambda b, w: [c.Text(b.split()) if b else '', c.Text(w.split()) if w else '']
    rows = [row('hoti daddulabhakkho', 'hoti daddulabhakkho'), row('vā hoti haṭabhakkho', ''),
            row('vā hoti', 'vā hoti'), row('kaṇabhakkho', 'haṭabhakkho'),
            row('vā hoti ācāmabhakkho', 'vā hoti ācāmabhakkho')]
    out = [(str(b), str(w)) for b, w in c._paired_again(rows, 0) if b != w]
    if on:
        assert out in ([('vā hoti kaṇabhakkho', '')], [('kaṇabhakkho vā hoti', '')])
    else:
        assert ('kaṇabhakkho', 'haṭabhakkho') in out


def test_a_formula_printed_once_less_is_an_omission():
    """AN 2.33-42, Cᵉ: three times in the VRI, twice in the witness."""
    from foureditions.alignment import collate as c
    formula = 'namo tassa bhagavato arahato sammāsambuddhassa'.split()
    base = ['udānesi'] + formula * 3 + ['yo']
    witness = ['udānesi'] + formula * 2 + ['yo']
    pairs = [(0, 0)] + [(i + 5, i) for i in range(1, 12)]
    assert c._disproved(pairs, base, witness) == []


OPENING = 'seyyathāpi bhikkhave gaṅgā nadī pācīnaninnā pācīnapoṇā pācīnapabbhārā evameva kho bhikkhave'


@pytest.mark.parametrize('on', [True, False])
def test_the_beginning_of_the_unit_is_not_cut(on, monkeypatch):
    """SN 46.77-88, Sᵉ and Kᵉ: the anchors were in a second sutta of the same lines."""
    from foureditions.alignment import collate as c
    own = ' '.join(f'pada{i}' for i in range(30))
    monkeypatch.setattr(c, '_trim_window', lambda b, w: c.Text(w.split()[45:]))
    monkeypatch.setattr(c, 'OWN_EDGE', on)
    witness = f'{OPENING} {own} pañcimāni bhikkhave uddhambhāgiyāni katamāni pañca ' + own
    text = c.Text([c.Word(w, (('A 1', i),)) for i, w in enumerate(witness.split())])
    out = c.trim_window(f'gaṅgāsuttaṃ {OPENING} {own}', text)
    assert (str(out) == witness) is on      # and with two copies, the cut is known by its place


def test_a_neighbour_that_opens_alike_is_still_cut(monkeypatch):
    """SN 37.14: the sutta before opens with the same words, and the unit's own beginning is there."""
    from foureditions.alignment import collate as c
    own = f'{OPENING} ' + ' '.join(f'pada{i}' for i in range(30))
    monkeypatch.setattr(c, '_trim_window', lambda b, w: c.Text(w.split()[14:]))
    witness = f'{OPENING} assaddho ahiriko anottappī kusīto {own}'
    text = c.Text([c.Word(w, (('A 1', i),)) for i, w in enumerate(witness.split())])
    assert str(c.trim_window(own, text)) == own


def test_terms_told_with_an_abbreviation_each_are_not_joined():
    """Vin VI.3, Eᵉ: «dhammena k. h. samaggena k. h.»; one long silence cost less than the short ones."""
    from foureditions.alignment import collate as c
    row = lambda b, w: [c.Text(b.split()) if b else '', c.Text(w.split()) if w else '']
    rows = []
    for term in ('asammukhā', 'appaṭipucchā', 'appaṭiññāya', 'anāpattiyā', 'adhammena', 'vaggena') * 2:
        rows += [row(term, term), row('kataṃ hoti', 'k h')]
    assert c._paired_again(rows, 0) == rows


def test_a_word_without_address_stays_inside_its_window(monkeypatch):
    """Vin VI.18, Eᵉ: a hyphen joined has no place on the sheet, and was told omitted."""
    from foureditions.alignment import collate as c
    monkeypatch.setitem(c.WINDOW_EXCEPTIONS, ('X 1', 'pts'), (('A 1', 2), ('A 1', 4)))
    text = c.Text([c.Word('a', (('A 1', 1),)), c.Word('b', (('A 1', 2),)), c.Word('c'),
                   c.Word('d', (('A 1', 4),)), c.Word('e', (('A 1', 5),))])
    sheets = {c.UNIT_ID: 'X 1', 'pts': [('A 1', 'a b x d e')]}
    assert str(c._window_exception(text, sheets, 'pts', {})) == 'b c d'


@pytest.mark.parametrize('uid, siglum, lemma, false', [
    ('SN 12.66', 'Ce', 'passanti', 'dakkhinti'),
    ('SN 46.54', 'Ce', 'paṭikūlasaññī', 'appaṭikkūlasaññī'),
    ('SN 46.77-88', 'Se', 'bojjhaṅge bhāvento', 'bojjhaṅgā bhāvetabbā katame'),
    ('MN 114', 'Ce', 'cīvaraṃ', 'piṇḍapātaṃ'),
    ('DN 34', 'Se', 'bahukārā', 'uppādetabbā'),
    ('AN 4.79', 'Ee', 'ko', 'ayaṃ')])
def test_the_false_notes_of_december_are_gone(uid, siglum, lemma, false):
    from foureditions.alignment import collate as c
    U, sheets = c._units(), {}
    texts = c.texts(U, c.locate(U, uid), {}, sheets=sheets)
    notes = c.variantes(texts, {}, sheets)
    assert notes and not [v for v in notes if v.base == lemma and v.readings.get(siglum) == false]


@pytest.mark.parametrize('uid, siglum, last', [
    ('Vin I.13', 'Ce', 3594), ('Vin I.13', 'Ee', 4125), ('Vin I.13', 'Se', 4125), ('Vin I.16', 'Ee', 1686),
    ('Vin IV.21', 'Ee', 85), ('Vin IV.95', 'Ee', 702), ('Vin VII.28', 'Ee', 19), ('AN 3.61', 'Ee', 880),
    ('SN 33.6-10', 'Ce', 44), ('SN 45.98-102', 'Ee', 34), ('SN 51.32', 'Ee', 58)])
def test_the_false_notes_of_28_december_are_gone(uid, siglum, last):
    from foureditions.alignment import collate as c
    U, sheets, report = c._units(), {}, {}
    texts = c.texts(U, c.locate(U, uid), {}, sheets=sheets)
    notes = c.variantes(texts, report, sheets)
    assert notes and not [v for v in notes if v.position == last and v.readings.get(siglum)]
    assert not [k for k in report if 'sin su sitio' in k]



@pytest.mark.parametrize('uid, title, text', [
    ('SN 1.4', {'Ee': 'accenti', 'Ms': 'accentisutta'},
     ('sāvatthinidānaṃ', {'Ce': 'sāvatthiyaṃ', 'Ee': '', 'Se': '', 'Ke': ''})),
    ('SN 45.29', {'Ee': 'vedanā', 'Ms': 'vedanāsutta'},
     ('sāvatthinidānaṃ', {'Ce': 'sāvatthiyaṃ', 'Ee': 'sāvatthi tatravoca', 'Se': 'sāvatthīnidānaṃ',
                          'Ke': 'sāvatthīnidānaṃ'})),
    ('Tha-ap 405', {'Ee': 'mettagū', 'Ce': 'mettaguttherāpadānaṃ', 'Se': 'tatiyaṃ mettaguttherāpadānaṃ',
                    'Ms': 'mettaguttheraapadāna'}, ('himavantassāvidūre', {'Ee': 'himavantass avidūre'}))])
def test_the_title_goes_in_a_note_of_its_own(monkeypatch, uid, title, text):
    """`TITLE_NOTE_APART` (2026-12-28): a reading that ran from the title into the text gave the title of Kᵉ and Sᵉ as
    their reading of a text they only lack."""
    from foureditions.alignment import collate as c

    def first(on):
        monkeypatch.setattr(c, 'TITLE_NOTE_APART', on)
        U, sheets = c._units(), {}
        texts = c.texts(U, c.locate(U, uid), {}, sheets=sheets)
        return [(v.position, v.base, dict(v.readings)) for v in c.variantes(texts, {}, sheets) if v.position <= 2]
    assert first(True) == [(1, first(True)[0][1], title), (2, *text)]
    assert any(len(base.split()) == 2 for _, base, _ in first(False))


def test_the_passages_of_a_file_are_listed_once_and_anew_when_it_is_read_again():
    from foureditions.alignment import collate as c
    from foureditions.sources import vri
    one = c._passages('s0301m')
    assert c._passages('s0301m') is one and one[1][id(one[0][7])] == 7
    vri._document.cache_clear()
    two = c._passages('s0301m')
    assert two is not one and two[1][id(next(vri.paragraphs('s0301m')))] == 0


CUT = frozenset({'dvem', 'vin', 'sam', 'an'})


@pytest.mark.parametrize('base, reading, short', [
    ('dvemāsappaṭicchannānaṃ', 'dvem', True),
    ('dvemāsappaṭicchannāya dvemāsaparivāsaṃ', 'dvem dvem', True),
    ('samannāgato vinayadharo paṇḍito tveva', 'sam vin paṇḍitotveva', True),
    ('samannāgato vinayadharo paṇḍito tveva', 'sam vin bālotveva', False),
    ('vinayadharo', 'vin vin', False),           # a word more than the base
    ('vinayadharo paṇḍito', 'vin', False),       # and one less
    ('vinaṃ', 'vin', False),                     # the niggahīta, not a cut
    ('ekamāsappaṭicchannānaṃ', 'dvem', False)])  # not that word
def test_a_word_cut_at_a_nasal_with_its_point_is_no_reading(base, reading, short):
    from foureditions.alignment import collate as c
    assert c.cut_at_a_nasal(base, reading, CUT) is short


def test_a_word_as_often_whole_as_with_a_point_is_not_cut():
    from foureditions.alignment import collate as c
    assert 'dvem' in c._printed_nasal_cuts('so saṅghaṃ dvem. dvem. yācati')
    assert 'saraṇam' not in c._printed_nasal_cuts('buddhaṃ saraṇam gacchāmi. dhammaṃ saraṇam.')


def test_a_form_also_printed_elided_is_cut_only_where_the_base_says_so():
    """`aṭṭh’ eva` counted as `aṭṭh` whole, and `aṭṭh. bhed.` passed for a reading (Vin VIII.56)."""
    from foureditions.alignment import collate as c
    raw = "kati bhūmiyo 'ti aṭṭh. bhed. bhūmiyo. aṭṭh' eva pārājikā. aṭṭh' ettha. bhed' -ānuvattā"
    cut = c._printed_nasal_cuts(raw)
    assert {'aṭṭh', 'bhed'} <= cut
    assert 'aṭṭh' not in c._printed_nasal_cuts(raw + ' aṭṭh aṭṭh')
    assert c.cut_at_a_nasal('aṭṭhārasa bhedakaravatthūni', 'aṭṭh bhed', cut)
    assert not c.cut_at_a_nasal('bhedānuvattadubbaca', 'bhed ānuvattā dubbaca', cut)


@pytest.mark.parametrize('uid, cut', [('Vin II.64', {'ūn'}), ('Vin VI.79', {'dvem'}), ('Vin VIII.56', {'aṭṭh'})])
def test_no_step_puts_the_cut_words_back(uid, cut):
    """`_tell_left_out` compares the two texts again, and gave them as readings."""
    from foureditions.alignment import collate as c
    U, sheets = c._units(), {}
    texts = c.texts(U, c.locate(U, uid), {}, sheets=sheets)
    notes = c.variantes(texts, {}, sheets)
    assert notes and not [v for v in notes if cut & set((v.readings.get('Ee') or '').split())]


def test_the_headings_of_the_mahasangiti_are_no_part_of_its_readings():
    """Dhs I.1: the heading of the next group hung from the word before it («nīvaraṇā
    nīvaraṇanīvaraṇasampayuttaduka»), or that of its own from the word after («upādinnattika …»)."""
    from foureditions.alignment import collate as c
    U, sheets, report = c._units(), {}, {}
    notes = c.variantes(c.texts(U, c.locate(U, 'Dhs I.1'), {}, sheets=sheets), report, sheets)
    ms = {v.position: (v.base, v.readings['Ms']) for v in notes if v.readings.get('Ms')}
    assert ms[23] == ('upādiṇṇupādāniyā', 'upādinnupādāniyā')
    assert 467 not in ms and 277 not in ms
    assert not [r for b, r in ms.values() if b == 'dhammā' and r != b]
    assert ms[195][1].startswith('cūḷantaraduka')           # against the VRI's own title it stands
