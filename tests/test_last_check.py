"""The base with all the notes of an edition, against its text: what is false is set aside (`last_check`, 2026-12-28)."""
from foureditions.apparatus import collated, last_check as lc

BASE = ('evaṃ me sutaṃ ekaṃ samayaṃ bhagavā sāvatthiyaṃ viharati jetavane anāthapiṇḍikassa ārāme so vicikicchaṃyeva '
        'antaraṃ karitvā jhāyati pajjhāyati nijjhāyati apajjhāyati evarūpaṃ kho brāhmaṇa bhagavā jhānaṃ na vaṇṇesi '
        'tatra kho bhagavā bhikkhū āmantesi bhikkhavoti bhadanteti te bhikkhū bhagavato paccassosuṃ').split()


def note(words, said, key, base=None):
    base = base or BASE
    words = words.split()
    a = next(i for i in range(len(base)) if base[i:i + len(words)] == words)
    return a, a + len(words), said.split(), key


def printed(*notes, base=None):
    out, i = [], 0
    base = base or BASE
    for a, b, said, _ in sorted(notes):
        out, i = out + base[i:a] + said, b
    return out + base[i:]


def false(words, notes, base=None):
    found, cancel = lc.Check(base or BASE, words, notes).false()
    return set(found), [keys for keys, _ in cancel]


def test_true_notes_stay():
    notes = [note('sāvatthiyaṃ', 'rājagahe', 1), note('na vaṇṇesi', 'vaṇṇesi', 2), note('tatra', 'atha', 3)]
    assert false(printed(*notes), notes) == (set(), [])


def test_a_word_told_twice_is_told_once():
    """MN 108: `na` in its own note and in the change of order beside it."""
    order = note('evarūpaṃ kho brāhmaṇa bhagavā jhānaṃ na', 'na evarūpaṃ kho brāhmaṇa bhagavā jhānaṃ', 2)
    assert false(printed(order), [note('apajjhāyati', 'apajjhāyati na', 1), order]) == ({1}, [])


def test_a_false_absence_and_a_word_of_another_place():
    notes = [note('nijjhāyati', '', 1), note('āmantesi', 'jetavane', 2), note('sāvatthiyaṃ', 'rājagahe', 3)]
    assert false(printed(notes[2]), notes) == ({1, 2}, [])


def test_notes_that_together_are_the_base_again():
    """Yam I.2: one adds `vedanā`, the next gives `khandho` for `vedanākkhandho`. No text is needed."""
    base = 'rūpaṃ rūpakkhandhoti āmantā vedanākkhandho saññākkhandho'.split()
    notes = [note('āmantā', 'āmantā vedanā', 1, base), note('vedanākkhandho', 'khandho', 2, base)]
    assert [keys for keys, _ in lc.Check(base, [], notes).cancelling()] == [[1, 2]]
    assert lc.Check(base, [], notes[:1]).cancelling() == []


def test_what_is_shared_out_between_two_notes_stays():
    """Vin VI.89: alone, each of the two leaves the edition worse explained; together they are what it prints."""
    base = BASE[:20] + 'ekāhadvīhatīhacatūha ca pañcāhapakkhadasannaṃ āpattimāha'.split() + BASE[20:]
    notes = [note('ekāhadvīhatīhacatūha', 'ekāhadvīhatīhacatūha ca pañcāha', 1, base),
             note('pañcāhapakkhadasannaṃ', 'pakkhadasānaṃ', 2, base)]
    assert false(printed(*notes, base=base), notes, base) == (set(), [])


def test_the_text_of_the_unit_beside(monkeypatch):
    """SN 22.14: the PTS's page has SN 22.12 as well, and the notes took `aniccā` from there."""
    base = 'rūpaṃ bhikkhave anattā vedanā anattā saññā anattā saṅkhārā anattā viññāṇaṃ anattā evaṃ passaṃ'.split()
    other = ' '.join(base).replace('anattā', 'aniccā').split()
    notes = [note('saññā anattā', 'saññā aniccā', 1, base)]
    monkeypatch.setattr(lc, '_beside', lambda unit: lc.joined(other)[0])
    text = other + 'dukkhaṃ sāvatthi tatra voca'.split() + base
    assert false(text, notes, base) == ({1}, [])
    # where the unit beside does not say it, the phrase decides nothing, but the edition prints the base there whole
    monkeypatch.setattr(lc, '_beside', lambda unit: '')
    assert not lc.Check(base, text, notes).printed(notes[0], notes)
    assert false(text, notes, base) == ({1}, [])
    # and what the edition does print stays, with the unit beside in the text or without it
    text = other + 'dukkhaṃ sāvatthi tatra voca'.split() + printed(*notes, base=base)
    assert false(text, notes, base) == (set(), [])


def test_the_collation_sets_them_aside_with_their_reason():
    order = note('evarūpaṃ kho brāhmaṇa bhagavā jhānaṃ na', 'na evarūpaṃ kho brāhmaṇa bhagavā jhānaṃ', 1)
    twice = note('apajjhāyati', 'apajjhāyati na', 0)
    notes = [{'_k': k, 'lema': ' '.join(BASE[a:b]), 'posicion': b, 'testigos': {'Se': {'lectura': ' '.join(said)}}}
             for a, b, said, k in (twice, order)]
    record, excluded, disputed, counts = {'lema_base': BASE, 'notas': notes}, {}, {(0, 'Se'): ()}, {}
    collated._set_aside_by_the_last_check('MN 108', record, excluded, disputed, counts, {'Se': printed(order)})
    assert list(excluded) == [(0, 'Se')] and not disputed and sum(counts.values()) == 1
    assert excluded[0, 'Se'][0] in (collated.LAST_CHECK_WORSE, collated.LAST_CHECK_PRINTED)


def test_absences_side_by_side_that_the_edition_prints():
    """SN 35.33, Cᵉ: six notes «om.», and all six sentences printed."""
    base = ('sabbaṃ bhikkhave jarādhammaṃ dutiyaṃ sabbaṃ bhikkhave byādhidhammaṃ tatiyaṃ sabbaṃ bhikkhave maraṇadhammaṃ '
            'catutthaṃ sabbaṃ bhikkhave sokadhammaṃ pañcamaṃ').split()
    notes = [note(w, '', i, base) for i, w in enumerate(('byādhidhammaṃ', 'maraṇadhammaṃ', 'sokadhammaṃ'))]
    long = BASE + base + BASE[::-1]
    notes = [(a + len(BASE), b + len(BASE), said, key) for a, b, said, key in notes]
    assert set(lc.Check(long, long, notes).chained(notes)) == {0, 1, 2}
    assert lc.Check(long, printed(*notes, base=long), notes).chained(notes) == {}


def test_a_note_that_runs_on_into_another_sutta():
    """AN 4.61, Eᵉ. In a unit of several suttas the opening said again is its own text (SN 34.20-27)."""
    base = 'cattārome bhikkhave jhāyī katame cattāro idha bhikkhave ekacco jhāyī uttamo ca pavaro cāti'.split()
    notes = [note('pavaro', 'pavaro cāti cattārome bhikkhave jhāyī katame', 1, base)]
    assert lc.Check(base, [], notes).crossing() == [1]
    assert lc.Check(base, [], [note('pavaro', 'pavaro ca hoti seṭṭho ca hoti', 1, base)]).crossing() == []


def test_a_heading_beside_the_lemma():
    note_ = {'lema': 'cattārimāni', 'testigos': {'Ke': {'lectura': 'cakkavaggo cattārīmāni'}}}
    assert collated._heading_beside(note_, 'Ke', 'cakkavaggo cattārīmāni', False, False)
    assert not collated._heading_beside(note_, 'Ke', 'sāvatthiyaṃ cattārīmāni', True, False)


def test_the_list_of_false_ones_is_for_the_note_it_names(monkeypatch):
    monkeypatch.setattr(collated, 'false_one_by_one', lambda: {('X 1', 5, 'Ee'): ('evaṃ', '')})
    out = {}
    record = {'notas': [{'_k': 0, 'posicion': 5, 'lema': 'evaṃ', 'testigos': {'Ee': {'silencio': 'om.'}}},
                        {'_k': 1, 'posicion': 5, 'lema': 'eva', 'testigos': {'Ee': {'silencio': 'om.'}}}]}
    collated._set_aside_one_by_one('X 1', record, out, {}, {})
    assert list(out) == [(0, 'Ee')]
