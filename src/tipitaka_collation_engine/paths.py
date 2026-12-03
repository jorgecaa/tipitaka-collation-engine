"""Project paths and configuration for the copied engine.

The package does not import `../foureditions`: it uses the engine under `src/`.
"""
from __future__ import annotations

import os
from pathlib import Path
import sys


def find_root() -> Path:
    override = os.environ.get('TIPITAKA_ENGINE_HOME') or os.environ.get('TIPITAKA_DEMO_HOME')
    if override:
        return Path(override).expanduser().resolve()
    here = Path(__file__).resolve()
    for candidate in (here.parent, *here.parents):
        if (candidate / 'sources.lock.json').is_file():
            return candidate
    if (Path.cwd() / 'sources.lock.json').is_file():
        return Path.cwd().resolve()
    return Path.cwd().resolve()


ROOT = find_root()
SRC = ROOT / 'src'
DATA = ROOT / 'data'
BUILD = ROOT / 'build'


def display(path) -> str:
    """A path as written in messages and JSON: relative to the project root."""
    value = Path(path)
    if not value.is_absolute():
        return value.as_posix()
    try:
        return value.relative_to(ROOT).as_posix()
    except ValueError:
        return os.path.relpath(value, ROOT).replace(os.sep, '/')


def configure() -> None:
    """Pin the workspace and make the local engine importable.

    Must be called before importing `foureditions`.
    """
    os.environ['FOUREDITIONS_HOME'] = str(ROOT)
    os.environ.setdefault('FOUREDITIONS_MS', '1')
    os.environ.setdefault('FOUREDITIONS_KE', '1')
    os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
    os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')
    os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1')
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))


def ensure_dirs() -> None:
    for path in (
        DATA / 'raw' / 'vri-xml',
        DATA / 'raw' / 'Canonical',
        DATA / 'raw' / 'khmer' / 'Canonical',
        DATA / 'raw' / 'bjt-roman',
        DATA / 'raw' / 'ms-pli',
        DATA / 'raw' / 'gretil' / 'Pali Text Society Edition (Ee)' / '2_sut' / '3_samyu',
        DATA / 'derived',
        DATA / 'manifests',
        DATA / 'cache',
        BUILD,
    ):
        path.mkdir(parents=True, exist_ok=True)
