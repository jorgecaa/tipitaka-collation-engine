# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""What the collation keeps in memory: the dictionary and the texts of the editions.

Jorge, 2026-12-26: «Cuando el código cargue dpd.db que SIEMPRE lo deje en la memoria ram y trabaje
con él desde ahí» and «Que SIEMPRE suba todas las fuentes de las ediciones del Canon Pali a RAM al
iniciar el cotejo».

- `dictionary(path)`: the copy in `/dev/shm` of a `dpd.db`, made the first time it is asked for and
  left there for every process and every later run, until the computer restarts. The file on disk is
  the truth: a copy that is not of that file is never read, nor overwritten.
- `load_editions()`: the files of the six editions, read whole into memory when a collation starts.
  They are the file cache's own pages, held by a mapping: the workers share them, and there is no
  second copy.
"""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.config.ram')

import fcntl
import glob
import hashlib
import os
import shutil
import sys

from .runtime import project_path

try:
    from foureditions.accelerators import ram_fast as _fast
except ImportError:                      # not compiled: the same, with Python's own calls
    _fast = None

SHM = '/dev/shm'
#: memory left to the rest when the dictionary is copied (bytes)
RESERVE = 2 << 30

#: what each edition is read from
EDITIONS = {
    'Bᵉ': ('vri-xml/*.xml',),
    'Sᵉ': ('Canonical/*', 'editorial/se/*.json'),
    'Kᵉ': ('khmer/Canonical/*.txt', 'khmer/*.json', 'khmer/*.tsv'),
    'Cᵉ': ('bjt-roman/**/*.json', 'revision-bjt/*capa.json'),
    'Mᵉ': ('ms-pli/**/*.json',),
    'Eᵉ': ('gretil/**/*ou.htm', 'pts-limpio/*', 'ocr-pts/**/*.json', 'revision-pts/transcripciones/*',
           'revision-pts/*.json'),
}


def _available() -> int:
    try:
        with open('/proc/meminfo') as fh:
            for line in fh:
                if line.startswith('MemAvailable:'):
                    return int(line.split()[1]) << 10
    except OSError:
        pass
    return 0


def in_memory(path: str) -> bool:
    if _fast is not None:
        return _fast.in_memory(path)
    return os.path.realpath(path).startswith(SHM + '/')


def _sample(path: str) -> tuple:
    """The size, the SQLite header (it carries the count of changes) and eight pieces of the file."""
    size = os.path.getsize(path)
    h = hashlib.sha256()
    with open(path, 'rb', buffering=0) as fh:
        for k in range(9):
            fh.seek(max(0, size - 4096) * k // 8)
            h.update(fh.read(4096))
    return size, h.hexdigest()


def _copies(path: str, sample: tuple) -> tuple:
    """Where the copy of `path` may be: the place the dictionary's other programs use, or, if another
    file is there, a name of its own."""
    return os.path.join(SHM, 'dpd.db'), os.path.join(SHM, f'dpd-{sample[1][:12]}.db')


def dictionary(path: str) -> str:
    """The path in memory of the dictionary `path`. Where there is no memory for it, `path` itself,
    and it is said."""
    if not os.path.isfile(path) or not os.path.getsize(path) or in_memory(path):
        return path
    sample = _sample(path)
    shared, own = _copies(path, sample)

    def ready():
        for p in (shared, own):
            if os.path.isfile(p) and os.path.getsize(p) == sample[0] and _sample(p) == sample:
                return p
        return None
    found = ready()
    if found:
        return found
    with open(path, 'rb') as fh:                  # one process copies, the others wait for it
        fcntl.flock(fh, fcntl.LOCK_EX)
        found = ready()
        if found:
            return found
        free = min(_available(), shutil.disk_usage(SHM).free) if os.path.isdir(SHM) else 0
        if free < sample[0] + RESERVE:
            print(f'WARNING: no memory for the dictionary ({sample[0] / 1e9:.1f} GB, '
                  f'{free / 1e9:.1f} GB free): it is read from disk, {path}', file=sys.stderr, flush=True)
            return path
        target = own if os.path.exists(shared) else shared
        if _fast is not None:
            _fast.copy(path, target)
        else:
            part = f'{target}.{os.getpid()}'
            try:
                shutil.copy2(path, part)
                os.replace(part, target)
            finally:
                if os.path.exists(part):
                    os.remove(part)
        print(f'dictionary in memory: {target} ({sample[0] / 1e9:.1f} GB)', file=sys.stderr, flush=True)
        return target


def edition_files() -> dict:
    """Edition → the files it is read from."""
    return {e: sorted({p for pattern in patterns for p in glob.glob(project_path(*pattern.split('/')), recursive=True)
                       if os.path.isfile(p)})
            for e, patterns in EDITIONS.items()}


_LOADED: dict = {}


def load_editions() -> dict:
    """Read the six editions into memory, once per process. Edition → (files, bytes, locked)."""
    if not _LOADED:
        for e, files in edition_files().items():
            size, locked = 0, bool(files)
            for path in files:
                if _fast is not None:
                    n, fast = _fast.hold(path)
                else:
                    with open(path, 'rb') as fh:
                        n, fast = len(fh.read()), False
                size, locked = size + n, locked and fast
            _LOADED[e] = (len(files), size, locked)
    return _LOADED
