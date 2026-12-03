"""Shared test-suite utilities.

Contains existing helpers —`access_source`, `import_sqlite3`— and
**expensive artifacts computed once per run**. Duration reports
(`PLAN-bateria.md`, step 1): the thirty slowest tests consume 570 of
610 seconds; `test_verdad` and `test_collate` account for 60 % by independently
collating identical units, sometimes in successive tests.

Fixtures cache **computation** and return **copies** of mutable data, preventing
one test's mutations from affecting another. Results are read only unless
explicitly copied. Cache correctness is enforced by
`test_revision.py::test_la_composicion_en_frio_coincide_con_la_cacheada`.

Use factories —`aparato('MN 1')`— rather than parametrization: tests request
different units by name.
"""
import copy
import importlib
import importlib.abc
import importlib.util
import json
import os
from pathlib import Path
import re
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault('FOUREDITIONS_HOME', str(ROOT))
_SHORT = json.loads((ROOT / 'src' / 'foureditions' / '_modules.json').read_text(encoding='utf-8'))
_SHORT.setdefault('ke', 'foureditions.sources.ke')


class _ShortNames(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """`import vri` in a test means `foureditions.sources.vri`. Tests only."""

    def find_spec(self, name, path=None, target=None):
        real = _SHORT.get(name)
        if path is None and real:
            try:
                if importlib.util.find_spec(real):
                    return importlib.util.spec_from_loader(name, self)
            except ImportError:
                pass
        return None

    def create_module(self, spec):
        return None

    def exec_module(self, module):
        # the import system returns whatever is in sys.modules at the end
        sys.modules[module.__name__] = importlib.import_module(_SHORT[module.__name__])


sys.meta_path.append(_ShortNames())


@pytest.fixture(autouse=True)
def workspace_for_legacy_fixtures(monkeypatch):
    """Scientific fixtures use a workspace; importing the package does not."""
    import os
    from foureditions.config import load_paths
    home = load_paths().home
    if home.is_dir() and os.path.abspath(os.curdir) != str(home):
        monkeypatch.chdir(home)

_IO = r'\b(open|connect|read_text|read_bytes|Path|join|listdir|glob|iterdir)\s*\([^)]*'


def access_source(fuente: str, name: str) -> bool:
    """Does code USE the source name in an input/output call?

    Mere mention is insufficient: documentation or enforcement may name a
    source without accessing it. Access requires the name in open/connect/Path/…
    """
    return bool(re.search(_IO + re.escape(name), fuente))


def import_sqlite3(fuente: str) -> bool:
    return bool(re.search(r'^\s*(import|from)\s+sqlite3\b', fuente, re.M))


# ------------------------------------------------- expensive session artifacts
@pytest.fixture(scope='session')
def unidades():
    """Project table (already cached in `collate._units`)."""
    return pytest.importorskip('collate')._units()


@pytest.fixture(scope='session')
def aparato():
    """`aparato(unit)` → `(base, variants, texts, report)`, collated ONCE.

    The expensive operation —seconds for a complete unit— formerly repeated
    by every test needing it.
    """
    co = pytest.importorskip('collate')
    hecho = {}

    def _apparatus(unit):
        if unit not in hecho:
            us = co._units()
            hecho[unit] = co.aparato(us, co.locate(us, unit))
        return hecho[unit]

    return _apparatus


@pytest.fixture(scope='session')
def base_de(aparato):
    """`base_de(unit)` → cleaned base in collation form.

    `_para_cotejar(aparato(unit)[0])` was repeated by half a dozen tests.
    A pure function of the base, so caching cannot alter its result.
    """
    co = pytest.importorskip('collate')
    hecho = {}

    def _base(unit):
        if unit not in hecho:
            hecho[unit] = co._for_collation(aparato(unit)[0] or '')
        return hecho[unit]

    return _base


@pytest.fixture(scope='session')
def bloques(aparato):
    """`blocks(unit)` → base layout as composed by `tex`."""
    co = pytest.importorskip('collate')
    hecho = {}

    def _blocks(unit):
        if unit not in hecho:
            us = co._units()
            k = co.locate(us, unit)
            hecho[unit] = (co.base_blocks(us, k) or co.layout_base(us, k)
                             or aparato(unit)[0])
        return hecho[unit]

    return _blocks


@pytest.fixture(scope='session')
def acta_de(tmp_path_factory, aparato, bloques):
    """`acta_de(unit)` → the actual compositor's collation record, computed ONCE.

    Deliberately named `acta_de`, since suites such as `test_revision` define
    their own dictionary fixture `acta`; a session fixture would shadow it.

    **Return a copy**: tests plant readings to exercise the reviewer; mutable
    cache results would make one test define the next test's initial state.
    """
    co = pytest.importorskip('collate')
    tex = pytest.importorskip('tex')
    root = tmp_path_factory.mktemp('actas')
    hecho = {}

    def _record(unit):
        if unit not in hecho:
            us = co._units()
            k = co.locate(us, unit)
            base, vs, txt, report = aparato(unit)
            path = root / (unit.replace(' ', '-').replace('.', '_') + '.acta.json')
            tex.document(us[k], bloques(unit), vs, txt, report, collation=base,
                          bloques=bloques(unit), record_path=str(path))
            hecho[unit] = json.loads(path.read_text())
        return copy.deepcopy(hecho[unit])

    return _record


@pytest.fixture(scope='session')
def ventanas(acta_de):
    """`ventanas(unit)` → reviewer `({edition: words}, {edition: raw})`.

    Return the same object, not a copy: these large lists are **never written**,
    only read by the reviewer; copying would cost more than computation.
    """
    rev = pytest.importorskip('revision')
    hecho = {}

    def _windows(unit):
        if unit not in hecho:
            hecho[unit] = rev._windows(acta_de(unit))
        return hecho[unit]

    return _windows


@pytest.fixture(scope='session')
def fabrica(base_de):
    """`fabrica(unit, semilla=3)` → fabricated witness, once per unit and seed.

    **Return a copy**: the ground-truth harness traverses this object; no test
    may leave it modified for the next test.
    """
    v = pytest.importorskip('verdad')
    hecho = {}

    def _fabricate(unit, seed=3):
        if (unit, seed) not in hecho:
            hecho[(unit, seed)] = v.fabricate(unit, base_de(unit),
                                                 seed=seed)
        return copy.deepcopy(hecho[(unit, seed)])

    return _fabricate


@pytest.fixture(autouse=True)
def _no_writes_in_data_or_editorial(monkeypatch):
    """No test may write in data/raw, data/support, editorial or outputs."""
    import builtins
    import io
    kept = [str(ROOT / d) + os.sep for d in ('data/raw', 'data/support', 'editorial', 'outputs')]
    real = builtins.open

    def guarded(file, mode='r', *args, **kwargs):
        if isinstance(file, (str, os.PathLike)) and set(mode) & set('wax+') \
                and os.path.abspath(os.fspath(file)).startswith(tuple(kept)):
            raise AssertionError(f'a test tried to write in {file}')
        return real(file, mode, *args, **kwargs)
    monkeypatch.setattr(builtins, 'open', guarded)
    monkeypatch.setattr(io, 'open', guarded)
