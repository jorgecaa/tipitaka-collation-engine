"""Modules compiled whole by Cython, sealed to their source (`PLAN-cython-colacion.md`, phases 6-7).

`build_cython.py` compiles some `.py` files as they are, in pure-Python mode, into
`<package dir>/_compiled/<stem>.cpython-*.so`, with the SHA-256 of the source beside it
(`<stem>.compiled-sha256`). Outside the package directory, so that `find_spec`, `module_file`,
the collation fingerprint and `python -m` keep seeing the `.py`.

Each such module begins with

    from foureditions.accelerators import pure as _pure
    _COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.x.y')

- imported under its dotted name, the compiled module is loaded in its place and the `.py` does not
  run at all: `install`, called by the package, puts `Finder` before Python's own —**only if the
  seal is the `.py`'s own SHA-256**: a compiled copy older than its source never runs—. Without
  the finder, `load` does the same from inside the `.py`, whose rest then runs in a discarded module;
- run as `__main__` (`python -m`), it loads the compiled module and calls its `_run_as_main()`, the
  module's `if __name__ == '__main__'` body as a function;
- the compiled module carries the `.py`'s `__file__` and `__spec__`.

`FOUREDITIONS_PURE_PY=1` (or, for `collate` alone, `FOUREDITIONS_COLLATE_PY=1`) keeps the `.py`.
"""
import glob
import hashlib
import importlib.machinery
import importlib.util
import os
import sys
import types


def _disabled(dotted: str) -> bool:
    if os.environ.get('FOUREDITIONS_PURE_PY') == '1':
        return True
    return (dotted == 'foureditions.alignment.collate'
            and os.environ.get('FOUREDITIONS_COLLATE_PY') == '1')


def paths(source: str) -> tuple:
    """`(compiled .so or None, seal path)` for a source file."""
    d, f = os.path.split(os.path.abspath(source))
    stem = os.path.splitext(f)[0]
    found = glob.glob(os.path.join(d, '_compiled', stem + '.cpython-*.so'))
    return (found[0] if found else None,
            os.path.join(d, '_compiled', stem + '.compiled-sha256'))


def _sealed(dotted: str, source: str):
    """The compiled copy of `source`; `None` when there is none, it is switched off, or its seal is
    not the source's SHA-256."""
    if _disabled(dotted):
        return None
    so, seal = paths(source)
    if so is None:
        return None
    try:
        with open(seal) as fh:
            sealed = fh.read().strip()
        with open(source, 'rb') as fh:
            if hashlib.sha256(fh.read()).hexdigest() != sealed:
                return None
    except OSError:
        return None
    return so


class Loader(importlib.machinery.SourceFileLoader):
    """Loads the compiled copy. For all the rest (`python -m`, reading the code) it is the `.py`'s."""

    def __init__(self, dotted: str, source: str, so: str):
        super().__init__(dotted, source)
        self._so = importlib.machinery.ExtensionFileLoader(dotted, so)

    def create_module(self, spec):
        return importlib.util.module_from_spec(
            importlib.util.spec_from_file_location(spec.name, self._so.path, loader=self._so))

    def exec_module(self, module):
        module.__file__ = self._so.path             # so `load` knows the compiled module
        try:
            self._so.exec_module(module)
        finally:
            module.__file__ = self.path             # seen from outside it is the source


#: left as it was: its `.py` hands over to the compiled copy by itself (Jorge, 2026-12-25)
BY_ITSELF = frozenset({'foureditions.rendering.tex'})


class Finder:
    """Finds the modules of this package that have a compiled copy sealed to their source."""

    @staticmethod
    def find_spec(name, path=None, target=None):
        if not path or not name.startswith('foureditions.') or name in BY_ITSELF:
            return None
        for folder in path:
            source = os.path.join(folder, name.rpartition('.')[2] + '.py')
            so = _sealed(name, source) if os.path.isfile(source) else None
            if so is not None:
                source = os.path.abspath(source)
                return importlib.util.spec_from_file_location(name, source, loader=Loader(name, source, so))
        return None


def install() -> None:
    if Finder not in sys.meta_path:
        sys.meta_path.insert(0, Finder)


def compiled(dotted: str, source: str):
    """The compiled module of `source`, loaded as `dotted` and in `sys.modules`, or `None`
    (`_sealed`)."""
    so = _sealed(dotted, source)
    if so is None:
        return None
    loader = importlib.machinery.ExtensionFileLoader(dotted, so)
    spec = importlib.util.spec_from_file_location(dotted, so, loader=loader)
    module = importlib.util.module_from_spec(spec)
    previous = sys.modules.get(dotted)
    sys.modules[dotted] = module
    try:
        loader.exec_module(module)
    except BaseException:
        if previous is None:
            sys.modules.pop(dotted, None)
        else:
            sys.modules[dotted] = previous
        raise
    # seen from outside it is the source: `find_spec(...).origin`, `module_file`, the
    # collation fingerprint and reading the code read the `.py`
    module.__file__ = os.path.abspath(source)
    module.__spec__ = importlib.util.spec_from_file_location(dotted, module.__file__)
    module.__loader__ = module.__spec__.loader
    return module


def _cython_or_stand_in() -> None:
    """The sealed modules `import cython` for `@cython.cclass`, that makes a record a C type when
    compiled and does nothing in Python. Where Cython is not installed, a module that does the same."""
    if 'cython' in sys.modules or importlib.util.find_spec('cython') is not None:
        return
    module = types.ModuleType('cython')
    module.cclass = lambda c: c
    module.compiled = False
    sys.modules['cython'] = module


def load(name: str, file: str, dotted: str):
    """Called at the top of a sealed module (see the module docstring)."""
    if file.endswith(('.so', '.pyd')):          # this is the compiled module itself
        return None
    _cython_or_stand_in()
    if name == '__main__':
        m = compiled(dotted, file)
        if m is not None:
            m._run_as_main()                          # exits
            sys.exit(0)
        return None
    if name == dotted:
        return compiled(dotted, file)
    return None
