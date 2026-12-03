"""Modules compiled whole by Cython, sealed to their source (`PLAN-cython-colacion.md`, phases 6-7).

`build_cython.py` compiles some `.py` files as they are, in pure-Python mode, into
`<package dir>/_compiled/<stem>.cpython-*.so`, with the SHA-256 of the source beside it
(`<stem>.compiled-sha256`). Outside the package directory, so that `find_spec`, `module_file`,
the collation fingerprint and `python -m` keep seeing the `.py`.

Each such module begins with

    from foureditions.accelerators import pure as _pure
    _COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.x.y')

- imported under its dotted name, the `.py` loads the compiled module under that name and puts
  it in `sys.modules` in its place —**only if the seal is the `.py`'s own SHA-256**: a compiled
  copy older than its source never runs—; the rest of the `.py` still runs in the discarded
  module (`import` returns what is in `sys.modules`), and what is costly at load it takes from
  `_COMPILED_MODULE` instead of doing it twice;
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


def compiled(dotted: str, source: str):
    """The compiled module of `source`, loaded as `dotted` and in `sys.modules`; `None` when
    there is none, it is switched off, or its seal is not the source's SHA-256."""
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


def load(name: str, file: str, dotted: str):
    """Called at the top of a sealed module (see the module docstring)."""
    if file.endswith(('.so', '.pyd')):          # this is the compiled module itself
        return None
    if name == '__main__':
        m = compiled(dotted, file)
        if m is not None:
            m._run_as_main()                          # exits
            sys.exit(0)
        return None
    if name == dotted:
        return compiled(dotted, file)
    return None
