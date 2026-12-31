"""`unknown`: an edition that omits a lemma is not shown again omitting the addition beside it
(`OMITS_ADDITION_TWICE`, Jorge 2026-12-11)."""
import collections

from foureditions.apparatus import unknown

UNIT = '<note type="collation-unit" status="collated" unit="MN 15"/>'


def note(n: int, text: str, lemma: str, position: int, rdgs: str) -> str:
    return (f'<note type="collation" n="{n}">{text}<app lemma="{lemma}" base-position="{position}">'
            f'{rdgs}</app></note>')


OMIT = '<rdg wit="{w}" silence="absent" unreliable="true"/>'


def run(raw: str, added: dict) -> dict:
    """`added`: per note number, the unreliable `<rdg>`s `with_unreliable` gave it."""
    getattr(unknown.notes_of, "cache_clear", lambda: None)()
    mine = unknown.notes_of(raw)
    sites = [unknown.site_of(m.group(0)) for m, _, _ in mine]
    out = {m.start(): ('', [], '', added.get(int(a['n']), '')) for m, a, _ in mine}
    told = collections.Counter()
    unknown._no_second_omission(mine, sites, out, told)
    return {int(a['n']): out[m.start()][3] for m, a, _ in mine}, told


def test_the_addition_beside_an_omitted_lemma_does_not_omit_it_again():
    """MN 15: Eᵉ omits «codito», and the addition on «codakena» right after it («Sᵉ inserts
    codakassa») would say again that Eᵉ omits."""
    raw = UNIT + note(50, 'Cᵉ Kᵉ Sᵉ cudito', 'codito', 591,
                      '<rdg wit="Ce" reading="cudito"/>') \
        + note(51, 'Sᵉ inserts codakassa', 'codakena', 592,
               '<rdg wit="Se" reading="codakena codakassa"/>')
    got, told = run(raw, {50: OMIT.format(w='Ee'), 51: OMIT.format(w='Ee') + OMIT.format(w='Ke')})
    assert 'wit="Ee"' in got[50]
    assert 'wit="Ee"' not in got[51]
    assert 'wit="Ke"' in got[51]          # Kᵉ does not omit the lemma beside: it stays
    assert told['omisiones del añadido que la edición ya omite en la nota vecina'] == 1


def test_an_abbreviation_beside_counts_too():
    """It is written `absent` in the end (`_as_printed`), after this rule has run: 154 omissions
    were left twice (2026-12-23)."""
    short = OMIT.replace('"absent"', '"abbreviates"')
    raw = UNIT + note(1, 'Cᵉ cudito', 'codito', 10, '<rdg wit="Ce" reading="cudito"/>') \
        + note(2, 'Cᵉ inserts bhante', 'bhante', 11, '<rdg wit="Ce" reading="me bhante"/>')
    for first, second in ((OMIT, short), (short, OMIT), (short, short)):
        got, _ = run(raw, {1: first.format(w='Ee'), 2: second.format(w='Ee')})
        assert 'wit="Ee"' in got[1] and 'wit="Ee"' not in got[2]


def test_a_repeated_word_does_not_take_the_reading_of_another_place():
    """DN 11: a passage Cᵉ prints once stood as its reading on 28 «kevaṭṭa» (2026-12-23)."""
    raw = UNIT + note(1, 'Eᵉ kevaddha', 'kevaṭṭa', 615, '<rdg wit="Ee" reading="kevaddha"/>') \
        + note(2, 'Eᵉ kevaddha', 'kevaṭṭa', 694, '<rdg wit="Ee" reading="kevaddha"/>')
    uid = unknown.notes_of(raw)[0][2]
    aside = {'Ce': {'que': {'lectura': 'tena saddhāpaṭilābhena'}, 'por': 'solo la reconstruye un camino'}}
    entry = {'cotejados': ['Ce', 'Ee'], 'lecturas': {'Ee': {'lectura': 'kevaddha'}}}
    record = {f'{uid}|1': {**entry, 'concuerda': {'Ce': {}}}, f'{uid}|2': {**entry, 'apartan': aside}}
    here, there = (unknown.values_of(raw, record, collections.Counter())[m.start()]
                   for m, _, _ in unknown.notes_of(raw))
    assert 'Ce:base' in here[0].split() and here[3] == ''
    assert 'tena saddhāpaṭilābhena' in there[3]


def test_a_reading_set_aside_says_the_words_it_answers_to_when_the_lemma_was_shortened():
    """Dhātuk I.23, «sādhu»: Kᵉ was set aside on «sādhu paññā kusalesu» (2026-12-23)."""
    raw = UNIT + note(1, 'Cᵉ sāhu', 'sādhu', 10, '<rdg wit="Ce" reading="sāhu"/>')
    uid = unknown.notes_of(raw)[0][2]

    def rdgs(**more):
        entry = {'cotejados': ['Ce', 'Ke', 'Se', 'Ms'], 'lecturas': {'Ce': {'lectura': 'sāhu'}},
                 'apartan': {'Ke': {'que': {'lectura': 'sāhuppaññākusalesu'}, 'por': 'puntaje 0.92'},
                             'Se': {'que': {'silencio': 'om.'}, 'por': 'puntaje 0.49'},
                             'Ms': {'que': {'lectura': 'sādhū'}, 'por': 'puntaje 0.49'}}, **more}
        (got,) = unknown.values_of(raw, {f'{uid}|1': entry}, collections.Counter()).values()
        return got[3]
    got = rdgs(lema_cotejo='sādhu paññā kusalesu', sin_recortar=['Ms'])
    assert 'wit="Ke" reading="sāhuppaññākusalesu" for="sādhu paññā kusalesu"' in got
    assert got.count(' for="') == 1            # not an omission, nor a reading of the short lemma
    assert 'Kᵉ sāhuppaññākusalesu (for sādhu paññā kusalesu)' in unknown.visible_of(got)
    assert ' for="' not in rdgs()              # a lemma that was not shortened


def test_a_reading_set_aside_leaves_out_the_words_of_the_base_put_in_it():
    """SN 47.43: Sᵉ prints no «maggasuttaṃ» (2026-12-23)."""
    lemma = 'maggasuttaṃ sāvatthinidānaṃ'
    raw = UNIT + note(1, 'Eᵉ maggo sāvatthi', lemma, 2, '<rdg wit="Ee" reading="maggo sāvatthi"/>')
    uid = unknown.notes_of(raw)[0][2]

    def rdgs(reading, **more):
        entry = {'cotejados': ['Ee', 'Se'], 'lecturas': {'Ee': {'lectura': 'maggo sāvatthi'}},
                 'apartan': {'Se': {'que': {'lectura': reading, **more}, 'por': 'puntaje 0.49'}}}
        (got,) = unknown.values_of(raw, {f'{uid}|1': entry}, collections.Counter()).values()
        return got[3]
    whole = 'maggasuttaṃ sāvatthīnidānaṃ'
    got = rdgs(whole, relleno=[1, 0])
    assert 'wit="Se" reading="sāvatthīnidānaṃ" for="sāvatthinidānaṃ"' in got
    assert unknown.visible_of(got) == 'Sᵉ sāvatthīnidānaṃ (for sāvatthinidānaṃ)'
    assert f'reading="{whole}"' in rdgs(whole) and ' for="' not in rdgs(whole)
    for said, silence in (('om.', 'absent'), ('abbr.', 'abbreviates')):
        # written `absent` in the end, as every abbreviation is (`_as_printed`)
        assert 'wit="Se" silence="absent" for="sāvatthinidānaṃ"' in \
            rdgs('maggasuttaṃ', relleno=[1, 0, said])
        entry = {'apartan': {'Se': {'que': {'lectura': 'maggasuttaṃ', 'relleno': [1, 0, said]}}}}
        assert unknown.printed_of(entry, 'Se', 'maggasuttaṃ', lemma) == \
            ({'silence': silence}, 'sāvatthinidānaṃ')
    # words that are not the base's are never taken away
    assert 'reading="maggo sāvatthīnidānaṃ"' in rdgs('maggo sāvatthīnidānaṃ', relleno=[1, 0])


def test_the_record_keeps_the_lemma_the_collation_compared():
    from foureditions.apparatus import collated
    n = {'lema': 'sādhu paññā kusalesu', 'posicion': 12,
         'testigos': {'Ce': {'lectura': 'sāhu paññā kusalesu'}}}
    assert collated.wide_lemma(n) == {}
    collated.trim_note(n, 0, 2)
    assert n['lema'] == 'sādhu' and n['testigos']['Ce']['lectura'] == 'sāhu'
    assert collated.wide_lemma(n) == {'lema_cotejo': 'sādhu paññā kusalesu'}


def test_a_cited_omission_beside_counts_too():
    raw = UNIT + note(1, 'Eᵉ absent', 'me', 10, '<rdg wit="Ee" silence="absent"/>') \
        + note(2, 'Cᵉ inserts bhante', 'bhante', 11, '<rdg wit="Ce" reading="me bhante"/>')
    got, _ = run(raw, {2: OMIT.format(w='Ee')})
    assert 'wit="Ee"' not in got[2]


def test_a_note_after_a_mark_beside_an_omitted_lemma_does_not_omit_it_again():
    """Dhs: Kᵉ omits «abyākatā», and «Eᵉ inserts …pe…» right after it said again «Kᵉ omits»."""
    raw = UNIT + note(1, 'Cᵉ Eᵉ avyākatā', 'abyākatā', 17514, '<rdg wit="Ce" reading="avyākatā"/>') \
        + ('<note type="collation" n="2">Eᵉ inserts …pe…<app after="abyākatā" base-position="17514">'
           '<rdg wit="Ee" silence="abbreviates"/></app></note>')
    got, _ = run(raw, {1: OMIT.format(w='Ke'), 2: OMIT.format(w='Ke') + OMIT.format(w='Se')})
    assert 'wit="Ke"' not in got[2]
    assert 'wit="Se"' in got[2]


def test_notes_apart_or_two_additions_keep_their_omissions():
    raw = UNIT + note(1, 'Eᵉ absent', 'iti', 10, '<rdg wit="Ee" silence="absent"/>') \
        + note(2, 'Cᵉ inserts bhante', 'me', 13, '<rdg wit="Ce" reading="me bhante"/>') \
        + note(3, 'Sᵉ inserts pi', 'so', 14, '<rdg wit="Se" reading="so pi"/>')
    got, _ = run(raw, {2: OMIT.format(w='Ee') + OMIT.format(w='Ke'), 3: OMIT.format(w='Ke')})
    assert 'wit="Ee"' in got[2]           # two words between: not beside
    assert 'wit="Ke"' in got[2] and 'wit="Ke"' in got[3]   # additions do not take from each other


def test_an_addition_of_two_editions_does_not_omit_it_again_either():
    """Ud 6.6: «Kᵉ Sᵉ insert neva», in the plural."""
    raw = UNIT + note(35, 'Kᵉ Sᵉ evaṃdiṭṭhi', 'evaṃdiṭṭhino', 308, '<rdg wit="Ke" reading="evaṃdiṭṭhi"/>') \
        + note(36, 'Kᵉ Sᵉ insert nāsassato', 'sassato', 309, '<rdg wit="Ke" reading="sassato nāsassato"/>')
    got, told = run(raw, {35: OMIT.format(w='Ee'), 36: OMIT.format(w='Ee')})
    assert 'wit="Ee"' in got[35] and 'wit="Ee"' not in got[36]


def test_no_edition_omits_both_a_lemma_and_the_addition_beside_it_in_the_xml():
    """Over the published XML, when there is one: no unreliable omission of an addition whose
    edition already omits the lemma of the note beside it.

    Accepted (Jorge, 2026-12-31): the places of `…pe…` where the edition prints only dots, set aside in the
    finished files (`xml_notes_blacklist.NOTATION`), whose omission stays as the record of it; and one older,
    `KNOWN`. Any other fails."""
    import glob, json, os, re
    from foureditions.apparatus import xml_notes, xml_notes_blacklist
    KNOWN = {('Paṭṭh VI.11', 'Ce', 3074)}
    with open(xml_notes_blacklist.NOTATION, encoding='utf-8') as fh:
        accepted = KNOWN | {(r['unidad'], r['testigo'], int(r['posicion'])) for r in json.load(fh)['lecturas']}
    files = sorted(glob.glob(os.path.join(xml_notes.XML, '*.mul.xml')))
    if not files:
        import pytest
        pytest.skip('no published XML')
    twice = []
    for f in files:
        raw = open(f, 'rb').read()
        raw = raw.decode('utf-16' if raw[:2] in (b'\xff\xfe', b'\xfe\xff') else 'utf-8')
        getattr(unknown.notes_of, "cache_clear", lambda: None)()
        mine = unknown.notes_of(raw)
        sites = [unknown.site_of(m.group(0)) for m, _, _ in mine]
        out = {m.start(): ('', [], '', ''.join(unknown.UNRELIABLE_RDG.findall(m.group(0))))
               for m, _, _ in mine}
        before = {start: value[3] for start, value in out.items()}
        unknown._no_second_omission(mine, sites, out, collections.Counter())
        for (m, _, unit), (_, position) in zip(mine, sites):
            left = out[m.start()][3]
            for rdg in re.findall(r'<rdg [^>]*/>', before[m.start()]):
                edition = re.search(r'wit="([^"]+)"', rdg)[1]
                if rdg not in left and (unit, edition, int(position)) not in accepted:
                    twice.append((os.path.basename(f), unit, edition, position))
    assert not twice, twice


def test_a_passage_written_out_in_part_is_told_apart_from_one_in_full():
    """docs/PLAN-peyyalas-ce.md, 2b: `full="partial"`, and «in full in part» in the visible text."""
    from foureditions.apparatus import unknown, xml_notes
    from foureditions.verification import verify
    size = {'extension': {'words': 677, 'from': 'dn-1:266', 'to': 'dn-1:284', 'marks': 4}}
    pages = {'full-words': '677', 'full-from': 'dn-1:266', 'full-to': 'dn-1:284'}
    for more, full, said in (({}, {'full': 'true'}, 'in full'),
                             ({'parcial': True}, {'full': 'partial'}, 'in full in part'),
                             (size, {'full': 'true', **pages}, 'in full (677 words)'),
                             ({'parcial': True, **size}, {'full': 'partial', **pages},
                              'in full in part (677 words)'),
                             ({'extension': {'words': 1}}, {'full': 'true', 'full-words': '1'},
                              'in full (1 word)')):
        entry = {'apartan': {'Ce': {'que': {'lectura': 'hoti so evaṃ', 'completa': True, **more}}}}
        got = unknown.unreliable_of('Ce', 'infull', entry, 'hoti so evaṃ', 'hoti')
        assert got == {'reading': 'hoti so evaṃ', **full}
        attributes = ' '.join(f'{k}="{v}"' for k, v in got.items())
        assert unknown.visible_of(f'<rdg wit="Ce" {attributes} unreliable="true"/>') == \
            f'Cᵉ hoti so evaṃ {said}'
        assert xml_notes._kind(f'Cᵉ {said}', False) == 'in full'
        assert verify._reading(f'Cᵉ {said}') == ''


def test_a_passage_after_a_word_that_is_a_reading_of_its_own_goes_beside_it():
    """AN 7.49, Eᵉ «paṭilīyati paṭikuṭati…» (docs/PLAN-peyyalas-ce.md, phase 6): the word is cited
    as any reading, and the passage goes in after «‖», never reliable."""
    from foureditions.apparatus import unknown
    entry = {'desplegados': {'Se': {'lectura': 'b c', 'completa': True, 'parcial': True},
                             'Ee': {'lectura': 'paṭilīyati paṭikuṭati', 'completa': True,
                                    'extension': {'words': 4}}}}
    rdgs = unknown.unfolded_of(entry, 'pts:AN:IV:51')
    assert rdgs == ('<rdg wit="Ee" reading="paṭilīyati paṭikuṭati" full="true" full-words="4" '
                    'facs="pts:AN:IV:51" unreliable="true"/>'
                    '<rdg wit="Se" reading="b c" full="partial" unreliable="true"/>')
    assert unknown.visible_of(rdgs) == 'Eᵉ paṭilīyati paṭikuṭati in full (4 words); Sᵉ b c in full in part'
    assert unknown.UNRELIABLE_RDG.sub('', rdgs) == '' and not unknown.unfolded_of({})
