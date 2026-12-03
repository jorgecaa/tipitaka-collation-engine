"""Phase 6 of the precision study: one dossier per sampled claim."""
import ast
import inspect

from foureditions.research.precision import dossier as d, remap


def _results(**over):
    a = {'verdict': 'match', 'reason': '', 'lemma': 'aṇu', 'content': 'anu', 'left': 'x',
         'right': 'y', 'claim_hypothesis': 'xanuy', 'base_hypothesis': 'xaṇuy',
         'window': 'PTS AN V 131', 'window_sha256': 'abc', 'stratum': 'reading-triple'}
    out = {'A': a, 'A_address': None, 'B': None, 'B_amended': None,
           'remap': {'remap': remap.CONTENT + remap.RENUMBERED, 'key': 'U 1|9|Ee'},
           'phase5': None}
    out.update(over)
    return out


def _claim():
    return ({'texto': 'Eᵉ anu', 'clausula': 'Eᵉ anu', 'clase': 'lectura', 'lectura': 'anu',
             'referencias': {'Be': '1.1', 'Ee': '5.131'}, 'direccion': {},
             'q': '0.99'},
            {'left': 'a b', 'right': 'c d', 'attrs': {'q': '0.99', 'Ee-facs': 'pts:AN:V:131'}})


def test_the_dossier_is_blind_to_stratum_concordance_and_score():
    claim, ctx = _claim()
    text = d.render('U 1|3|Ee', claim, ctx, _results(), {k: 'v' for k in d.SOURCES})
    for word in ('triple', 'double', 'stratum', 'estrato', '0.99', 'agree'):
        assert word not in text


def test_it_names_the_facsimile_and_translates_the_verdict():
    claim, ctx = _claim()
    text = d.render('U 1|3|Ee', claim, ctx, _results(), {k: 'v' for k in d.SOURCES})
    assert '`pts:AN:V:131`' in text
    assert '**coincide** (`match`)' in text
    assert 'con otro número de nota' in text and 'U 1|9|Ee' in text


def test_only_ee_has_a_scan_layer():
    claim, ctx = _claim()
    text = d.render('U 1|3|Se', claim, ctx, _results(), {k: 'v' for k in d.SOURCES})
    assert 'No hay capa B para este testigo' in text


def test_file_names_are_stable():
    assert d.file_name('Tha-ap 104|6|Ee') == 'Tha-ap-104_6_Ee.md'


def test_it_shares_no_decision_of_the_collation():
    tree = ast.parse(inspect.getsource(d))
    names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))
             for a in n.names}
    assert not names & {'verify', 'collate', 'colony', 'expansion', 'tex'}
