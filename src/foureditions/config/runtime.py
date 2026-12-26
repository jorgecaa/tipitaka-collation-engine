# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""Logical workspace paths and source locations, independent of the checkout."""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.config.runtime')

import importlib.util
import json
import os
import pickle
from pathlib import Path
import tomllib

from .paths import load_paths


#: **The collation works on three cores, always** (Jorge, 2026-12-26: «siempre la colación debe
#: ejecutarse SOLO con 3 núcleos de forma eficiente»): three working processes; the one that hands
#: out the work only waits.
CORES = 3


def workers(name: str = 'COLACIONADA_PROCESOS') -> int:
    """The processes a step of the collation works with: three. The variable `name` may only ask for
    fewer (the tests)."""
    asked = os.environ.get(name, '')
    return min(CORES, int(asked)) if asked.isdigit() and int(asked) > 0 else CORES


def _core_of(cpu: int) -> str:
    """The physical core of a logical processor, by the list of those that share it."""
    try:
        return Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list').read_text().strip()
    except OSError:
        return str(cpu)


def keep_to_cores() -> set:
    """Tie this process, and those it starts, to three of the cores it may use: the last ones, for
    the first is where the system does its own work. The logical processors it is left with."""
    if not hasattr(os, 'sched_setaffinity'):
        return set(range(min(CORES, os.cpu_count() or 1)))
    allowed, by_core = os.sched_getaffinity(0), {}
    for cpu in sorted(allowed):
        by_core.setdefault(_core_of(cpu), set()).add(cpu)
    kept = set().union(*list(by_core.values())[-CORES:])
    if kept != allowed:
        os.sched_setaffinity(0, kept)
    return kept


def workspace_root() -> str:
    return str(load_paths().home)


_LAYOUTS: dict = {}


def _layout(path: str):
    """The `paths` of a layout file, read again only when the file changes; None if there is none."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    stamp = (st.st_mtime_ns, st.st_size, st.st_ino)
    got = _LAYOUTS.get(path)
    if got is None or got[0] != stamp:
        got = _LAYOUTS[path] = (stamp, json.loads(Path(path).read_text())['paths'])
    return got[1]


def kept_in_run(name: str, make):
    """`make()`, once per regeneration: its processes, of all its rounds, share the result in the
    rounds folder (`collated.ROUNDS_FOLDER`). For what depends only on the sources, that do not
    change while it runs. Without the folder, `make()`."""
    folder = os.environ.get('COLACIONADA_VUELTAS')
    if not folder or not os.path.isdir(folder):
        return make()
    path = os.path.join(folder, name + '.una')
    try:
        with open(path, 'rb') as fh:
            return pickle.load(fh)
    except (OSError, EOFError, pickle.UnpicklingError):
        pass
    got = make()
    with open(f'{path}.{os.getpid()}', 'wb') as fh:
        pickle.dump(got, fh, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(f'{path}.{os.getpid()}', path)
    return got


def project_path(*parts) -> str:
    paths = load_paths()
    home = paths.home
    logical = Path(os.path.join(*(str(p) for p in parts))) if parts else Path('.')
    if logical.is_absolute():
        return str(logical)
    if not logical.parts:
        return str(home)
    layout = home / 'workspace-layout.json'
    mapping = _layout(str(layout))
    if mapping is not None:
        first, *rest = logical.parts
        if first in mapping:
            target = Path(mapping[first])
            category, *suffix = target.parts
            base = {'data': paths.data, 'editorial': paths.editorial,
                    'outputs': paths.outputs}.get(category)
            if category == 'var' and first in ('.cache-cotejo', '.pytest_cache', '.tmp-sub', 'build'):
                base = paths.cache
            return str((base / Path(*suffix) if base else home / target) / Path(*rest))
    first = logical.parts[0] if logical.parts else ''
    if first.startswith('revision-') or first in ('blacklist.txt', 'formas-validas.json'):
        base = paths.editorial
    elif first in ('tipitaka-collated', 'visor', 'salida-tex', 'informes', 'escaneos-pts'):
        base = paths.outputs
    elif first in ('Canonical', 'Non-Canonical', 'vri-xml', 'vri-extra', 'bjt-roman',
                    'bjt-fuente', 'gretil', 'ms-pli', 'fuentes', 'fuentes-originales', 'ocr-pts') or \
            first.endswith(('.json', '.tsv', '.xlsx', '.sqlite', '.pdf')):
        base = paths.data
    else:
        base = home
    return str(base / logical)


def module_name(name: str) -> str:
    registry = json.loads((Path(__file__).resolve().parents[1] / '_modules.json').read_text())
    return registry.get(name, name)


def output_path(*parts) -> str:
    """A regeneration stage has its own tree; normal readers use published paths."""
    staging = os.environ.get('FOUREDITIONS_SALIDAS')
    return os.path.join(staging, *(str(p) for p in parts)) if staging else project_path(*parts)


def module_file(name: str) -> str:
    spec = importlib.util.find_spec(module_name(name))
    if spec is None or not spec.origin:
        raise ImportError(name)
    return spec.origin


def code_files(*patterns) -> list[str]:
    root = Path(__file__).resolve().parents[1]
    return sorted({str(p) for pattern in patterns for p in root.rglob(pattern)
                   if '__pycache__' not in p.parts})


def dependency_files(name: str) -> list[str]:
    spec = importlib.util.find_spec(name)
    if not spec or not spec.origin:
        return []
    origin = Path(spec.origin)
    if not spec.submodule_search_locations:
        return [str(origin)]
    paths = [str(p) for p in origin.parent.rglob('*')
                  if p.is_file() and p.suffix in ('.py', '.so', '.json', '.pickle', '.pkl', '.bin')
                  and '__pycache__' not in p.parts]
    return sorted(paths)


def logical_name(path: str) -> str:
    """Stable identifiers for hashes; changing a workspace location is not data."""
    path = Path(path).resolve()
    package = Path(__file__).resolve().parents[1]
    try:
        return 'code/' + path.relative_to(package).as_posix()
    except ValueError:
        pass
    paths = load_paths()
    layout = paths.home / 'workspace-layout.json'
    if layout.exists():
        for logical, target in sorted(json.loads(layout.read_text())['paths'].items(),
                                      key=lambda item: len(item[1]), reverse=True):
            candidate = paths.home / target
            try:
                rest = path.relative_to(candidate)
                return logical + ('/' + rest.as_posix() if str(rest) != '.' else '')
            except ValueError:
                pass
    for base in (paths.home, paths.data, paths.editorial, paths.outputs):
        try:
            return path.relative_to(base).as_posix()
        except ValueError:
            pass
    return path.name


def resource_path(name: str, default: str = '') -> str:
    """External resources are configurable; legacy defaults are documented."""
    env = os.environ.get('FOUREDITIONS_' + name.upper())
    if env:
        return os.path.expanduser(env)
    config = os.environ.get('FOUREDITIONS_CONFIG')
    if config:
        path = Path(config).expanduser().resolve()
        value = tomllib.loads(path.read_text()).get('resources', {}).get(name)
        if value:
            value = Path(value).expanduser()
            return str(value if value.is_absolute() else path.parent / value)
    return os.path.expanduser(default)
