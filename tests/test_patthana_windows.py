"""The windows of the Paṭṭhāna (`data/units/patthana-ventanas.json`; docs/PLAN-patthana.md, phase 1):
the whole base in one section and only one, every section placed or declared absent in the six
editions, its words those of the source, and a changed source stops the collation."""
import json
import os

import pytest

from foureditions.alignment import patthana_windows as w
from foureditions.alignment import patthana_windows_build as g


def _there():
    try:
        return os.path.isfile(w.PATH) and all(os.path.isfile(p) for e in w.EDITIONS for p in w.source_files(e))
    except (OSError, KeyError, ValueError):
        return False


pytestmark = pytest.mark.skipif(not _there(), reason='the Paṭṭhāna sources are not in this copy')


@pytest.fixture(scope='module')
def windows():
    return w.load()


def test_the_base_is_in_one_section_and_only_one(windows):
    at = 0
    for s in windows['secciones']:
        a, b = w.span(s, 'vri')
        assert a == at and b > a, s['id']
        at = b
    assert at == len(w.stream('vri').words) == 370_994
    assert len({s['id'] for s in windows['secciones']}) == len(windows['secciones'])


@pytest.mark.parametrize('edition', w.EDITIONS)
def test_every_section_has_its_words_or_is_declared_absent(windows, edition):
    record, at = windows['ediciones'][edition], []
    for s in windows['secciones']:
        if 'ausente' in s[edition]:
            assert s[edition]['ausente'] in (w.NOT_PRINTED, w.ABBREVIATED, w.OUT_OF_COPY), s['id']
            assert w.text_of(s, edition) == ''
        else:
            assert w.text_of(s, edition), s['id']        # its control words are checked there
            at.append(w.span(s, edition))
    x = w.stream(edition)
    rest = [(x.word(r['inicio']), x.word(r['fin'], last=True) + 1) for r in record['resúmenes'] + record['huecos']]
    end = 0                                              # windows, summaries and gaps: all its text, once
    for a, b in sorted(at + rest):
        assert a == end, x.place(a)
        end = b
    assert end == len(x.words) == record['palabras']


def test_every_page_of_the_pts_has_a_section(windows):
    from foureditions.sources import gretil
    x, seen = w.stream('pts'), set()
    spans = [w.span(s, 'pts') for s in windows['secciones'] if 'inicio' in s['pts']]
    spans += [(x.word(r['inicio']), x.word(r['fin'], last=True) + 1) for r in windows['ediciones']['pts']['resúmenes']]
    for a, b in spans:
        seen |= {x.pieces[k][1] for k in range(x.piece(a), x.piece(b - 1) + 1)}
    assert seen == {f'{v} {n}' for v in w.PTS_VOLUMES for n in gretil.paginas(v)}
    assert len(seen) == 549


def _sums(monkeypatch, sums, whole, tmp_path, root, e, changed):
    if e != changed:
        return sums(e)
    with monkeypatch.context() as m:
        m.setattr(w, 'workspace_root', lambda: str(tmp_path))
        m.setattr(w, 'source_files', lambda x: [str(tmp_path / os.path.relpath(p, root)) for p in whole(x)])
        return sums(e)


@pytest.mark.parametrize('edition', w.EDITIONS)
def test_one_letter_changed_in_a_source_stops_it(monkeypatch, tmp_path, edition):
    # a root whose files are those of the project, but one: the compiled module keeps its own `open`
    root, whole, target = w.workspace_root(), w.source_files, w.source_files(edition)[0]
    for path in whole(edition):
        copy = tmp_path / os.path.relpath(path, root)
        copy.parent.mkdir(parents=True, exist_ok=True)
        if path == target:
            data = bytearray(open(path, 'rb').read())
            data[data.index(b'a', len(data) // 2)] = ord('i')
            copy.write_bytes(bytes(data))
        else:
            copy.symlink_to(path)
    sums = w.files_sha
    monkeypatch.setattr(w, 'files_sha', lambda e: _sums(monkeypatch, sums, whole, tmp_path, root, e, edition))
    with pytest.raises(w.WindowsError, match='no corresponden'):
        w.load.__wrapped__()


def test_a_wrong_place_is_not_accepted(windows):
    s = next(s for s in windows['secciones'] if s['id'] == 'Paṭṭh III.1/2')
    moved = {**s, 'se': {**s['se'], 'palabras': s['se']['palabras'] + 1}}
    with pytest.raises(w.WindowsError, match='palabras de control'):
        w.text_of(moved, 'se')


def test_the_corrections_by_hand_are_in_the_file(windows):
    with open(g.EXCEPTIONS, encoding='utf-8') as fh:
        data = json.load(fh)
    for e in data['excepciones']:
        assert e['motivo'] and e['fecha']
        s, = [s for s in windows['secciones'] if all(s[c] == e['sección'].get(c) for c in g.KEYS)]
        row = s[e['edición']]
        assert row['origen'] == 'revisado' and row['motivo'] == e['motivo']
        if 'ausente' in e:
            assert row['ausente'] == e['ausente']
        else:
            assert row['inicio'] == e.get('corte', e.get('inicio'))


def test_the_units_of_d3_are_read(windows):
    order = list(dict.fromkeys(s['unidad'] for s in windows['secciones']))
    assert order.index('Paṭṭh V.5') == order.index('Paṭṭh V.2') + 1 == order.index('Paṭṭh V.3') - 1
    files = {s['vri']['inicio'].split(':')[0] for s in w.sections('Paṭṭh IV.1', windows)}
    assert files == {'abh03m9', 'abh03m10'}


def test_a_formula_is_cut_where_it_is_first_printed(windows):
    """Cᵉ prints the rūpāvacaraduka and the arūpāvacaraduka in one entry, without titles."""
    s = {s['matriz']: s for s in w.sections('Paṭṭh VI.2', windows)}
    assert w.text_of(s['rūpāvacaradukaṃ'], 'bjt').startswith('na rūpāvacaraṃ dhammaṃ')
    assert w.text_of(s['arūpāvacaradukaṃ'], 'bjt').startswith('na arūpāvacaraṃ dhammaṃ')


@pytest.mark.parametrize('edition', [e for e in w.EDITIONS if e != 'vri'])
def test_no_cut_parts_a_sentence(windows, edition):
    """A closing («… niṭṭhitaṃ») ends its section, and a loose `na` goes with what it denies."""
    y = w.stream(edition)
    for s in windows['secciones']:
        if 'inicio' in s[edition]:
            a, b = w.span(s, edition)
            assert g._closing(y, a, b) == a, s['id']
            assert g.fold(y.words[b - 1]) not in ('na', 'no'), s['id']


def test_near_formulas_that_differ_in_a_denial_are_told_apart(windows):
    """The tikatika of the paccanīya goes on in Paṭṭh VI.5 with `naakusala` and `naabyākata`; the
    formulas of `nakusala` and `naabyākata` before it are of Paṭṭh VI.4."""
    s = w.sections('Paṭṭh VI.5', windows)[0]
    assert w.text_of(s, 'vri').startswith('naakusalaṃ nasukhāya vedanāya sampayuttañca naabyākataṃ')
    assert w.text_of(s, 'se').startswith('nākusalaṃ nasukhāyavedanāyasampayuttañca nābyākataṃ')
    assert w.text_of(s, 'bjt').startswith('na akusalaṃ na sukhāya vedanāya sampayuttañca na abyākataṃ')


def test_a_section_cut_short_is_not_given_to_the_next(windows):
    """Cᵉ prints of the sahajātavāra of the saññojanaduka two words, the same that open the next."""
    s, = [s for s in w.sections('Paṭṭh III.1', windows)
          if s['matriz'] == 'saññojanadukaṃ' and s['capítulo'] == 'sahajātavāro']
    assert w.text_of(s, 'bjt') == 'saññojanaṃ dhammaṃ'
    assert w.text_of(s, 'se') == 'saññojanaṃ dhammaṃ sahajāto …pe…'
