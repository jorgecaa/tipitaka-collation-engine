#!/usr/bin/env python3
"""build_cython — compiles the Cython accelerators and sealed pure-Python modules.

**It is optional by construction**: if the `.so` files are present, the C
aligner and compiled modules run automatically; if not —another machine,
another Python version—, everything runs in pure Python.

    python3 -m foureditions.cli.build_cython          # compiles if needed
    python3 -m foureditions.cli.build_cython --clean  # removes .so, .c and build artifacts

**Cython must be 3.x**: 0.29.x does not generate C that compiles against the
Python 3.14 API.
"""
from __future__ import annotations

from pathlib import Path
import argparse
import glob
import hashlib
import os
import shutil
import subprocess
import sys

_PKG = Path(__file__).resolve().parents[1]
ROOT_PATH = (_PKG / "accelerators").resolve()
ROOT = str(ROOT_PATH)
MODULES = ('collatex_fast', 'colony_fast', 'sequences_fast', 'elementary_fast',
           'simd_fast', 'arena_fast', 'vocab_fast',
           'words_fast',
           'norm_fast', 'forms_fast', 'marks_fast', 'prep_fast',
           'expand_fast',
           'rows_fast',
           'xml_fast',
           'verify_fast',
           'bounds_fast',
           'books_fast')
#: Compiler flags. `-O3`; AVX2 is not a global flag: the kernels of `simd.h` carry their own
#: `target("avx2")` and are chosen at run time, so the modules run on any x86-64.
CFLAGS = ['-O3']
#: Those carrying NASM routines: the `.asm` is assembled to a `.o` and linked inside.
NASM = {'elementary_fast': 'elementary.asm'}
#: Libraries a module links against (`expand_fast` calls SQLite's C API).
LIBRARIES = {'expand_fast': ['sqlite3']}
PYXS = [str(ROOT_PATH / f'{m}.pyx') for m in MODULES]
#: Python modules compiled as they are, in pure-Python mode: `(dotted name, source)`.
#: Beside each `.so` goes the SHA-256 of the source it was compiled from
#: (`<name>.compiled-sha256`). Both go to `_compiled/` beside the source, out of the
#: package directory: the `.py` loads them itself when the seal matches its own SHA-256.
PURE = [('foureditions.alignment.collate', str((_PKG / 'alignment' / 'collate.py').resolve())),
        ('foureditions.rendering.tex', str((_PKG / 'rendering' / 'tex.py').resolve())),
        ('foureditions.apparatus.collated', str((_PKG / 'apparatus' / 'collated.py').resolve())),
        ('foureditions.apparatus.xml_notes', str((_PKG / 'apparatus' / 'xml_notes.py').resolve())),
        ('foureditions.verification.verify', str((_PKG / 'verification' / 'verify.py').resolve())),
        ('foureditions.apparatus.revision', str((_PKG / 'apparatus' / 'revision.py').resolve())),
        ('foureditions.verification.ground_truth', str((_PKG / 'verification' / 'ground_truth.py').resolve())),
        ('foureditions.apparatus.unknown', str((_PKG / 'apparatus' / 'unknown.py').resolve())),
        ('foureditions.apparatus.xml_notes_new_style',
         str((_PKG / 'apparatus' / 'xml_notes_new_style.py').resolve())),
        ('foureditions.alignment.patthana_align', str((_PKG / 'alignment' / 'patthana_align.py').resolve())),
        ('foureditions.alignment.patthana_milestones', str((_PKG / 'alignment' / 'patthana_milestones.py').resolve())),
        ('foureditions.alignment.patthana_pts', str((_PKG / 'alignment' / 'patthana_pts.py').resolve())),
        ('foureditions.alignment.patthana_windows', str((_PKG / 'alignment' / 'patthana_windows.py').resolve())),
        ('foureditions.alignment.own_path', str((_PKG / 'alignment' / 'own_path.py').resolve())),
        ('foureditions.sources.pts_strip', str((_PKG / 'sources' / 'pts_strip.py').resolve())),
        ('foureditions.sources.pts_corruption', str((_PKG / 'sources' / 'pts_corruption.py').resolve())),
        ('foureditions.sources.pts_xml', str((_PKG / 'sources' / 'pts_xml.py').resolve())),
        ('foureditions.sources.ce_peyyala', str((_PKG / 'sources' / 'ce_peyyala.py').resolve())),
        ('foureditions.sources.ce_xml', str((_PKG / 'sources' / 'ce_xml.py').resolve())),
        ('foureditions.alignment.ee_apart', str((_PKG / 'alignment' / 'ee_apart.py').resolve())),
        ('foureditions.verification.patthana_verify', str((_PKG / 'verification' / 'patthana_verify.py').resolve()))]


def _safe_pkg_path(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(_PKG):
        raise ValueError(f'path outside package root: {resolved}')
    return resolved


def _compiled_dir(src: str) -> Path:
    src_path = _safe_pkg_path(Path(src))
    return _safe_pkg_path(src_path.parent / '_compiled')


def _compiled_path(src: str, suffix: str) -> str:
    """`<dir>/_compiled/<stem><suffix>` for a pure-mode source."""
    src_path = _safe_pkg_path(Path(src))
    return str(_safe_pkg_path(_compiled_dir(src) / (src_path.stem + suffix)))


def compiled() -> list:
    """The paths of this interpreter's `.so` files that are already compiled."""
    found = []
    for m in MODULES:
        for f in glob.glob(str(ROOT_PATH / f'{m}*.so')):
            found.append(f)
    for _name, src in PURE:
        found.extend(glob.glob(_compiled_path(src, '.cpython-*.so')))
    return found


def not_compiled() -> list:
    """What would run in pure Python: the modules of `PURE` without a compiled copy sealed to their
    source, or switched off, and the accelerators without their `.so`."""
    from foureditions.accelerators import pure
    out = []
    for name, src in PURE:
        so, seal = pure.paths(src)
        ok = so and os.path.exists(seal) and not pure._disabled(name) and \
            Path(seal).read_text().strip() == hashlib.sha256(Path(src).read_bytes()).hexdigest()
        if not ok:
            out.append(name)
    return out + [m for m in MODULES if not glob.glob(str(ROOT_PATH / f'{m}*.so'))]


def require_compiled() -> None:
    """Refuse to regenerate in pure Python (Jorge, 2026-12-13: «el uso de python en regeneración
    queda prohibido en este repo»). A stale seal falls back to it without a word."""
    left = not_compiled()
    if left:
        raise SystemExit(f'No se regenera en Python puro. Sin compilar: {", ".join(left)}. '
                         'Antes: python3 -m foureditions.cli.build_cython')


def main(argv: list) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--clean', action='store_true',
                    help='remove compiled .so, generated .c and build artifacts')
    args = ap.parse_args(argv)

    if args.clean:
        for m in MODULES:
            for patron in (f'{m}*.so', f'{m}.c'):
                for f in glob.glob(str(ROOT_PATH / patron)):
                    _safe_pkg_path(Path(f)).unlink()
                    print('removed', os.path.basename(f))
        for _name, src in PURE:
            src_path = _safe_pkg_path(Path(src))
            stem = str(src_path.with_suffix(''))
            targets = (glob.glob(stem + '.cpython-*.so') + [stem + '.c']
                       + glob.glob(_compiled_path(src, '.cpython-*.so'))
                       + [_compiled_path(src, '.compiled-sha256')])
            for f in targets:
                p = _safe_pkg_path(Path(f))
                if p.exists():
                    p.unlink()
                    print('removed', p.name)
        build_dir = _safe_pkg_path(ROOT_PATH / 'build')
        if build_dir.is_dir():
            shutil.rmtree(build_dir)
            print('removed build/')
        return 0

    try:
        import Cython
    except ImportError:
        print('Cython not found: aligner will run in pure Python', file=sys.stderr)
        return 1
    if Cython.__version__.split('.')[0] == '0':
        print(f'Cython {Cython.__version__} cannot compile for Python '
              f'{sys.version_info.major}.{sys.version_info.minor}: 3.x is required',
              file=sys.stderr)
        return 1

    from Cython.Build import cythonize
    from setuptools import Extension, setup
    print(f'compiling with Cython {Cython.__version__} and Python '
          f'{sys.version_info.major}.{sys.version_info.minor}')
    build_dir = _safe_pkg_path(ROOT_PATH / 'build')
    build_lib = _safe_pkg_path(build_dir / 'lib')
    build_temp = _safe_pkg_path(build_dir / 'temp')
    script_args = ['build_ext', '--inplace',
                   '--build-lib', str(build_lib),
                   '--build-temp', str(build_temp)]
    extensions = []
    for m, pyx in zip(MODULES, PYXS):
        objects = []
        if m in NASM:
            if not shutil.which('nasm'):
                print(f'no hay nasm: {m} no se compila (se usa Python)', file=sys.stderr)
                continue
            asm_src = _safe_pkg_path(ROOT_PATH / NASM[m])
            obj = _safe_pkg_path(build_dir / (asm_src.stem + '.o'))
            obj.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(['nasm', '-f', 'elf64', str(asm_src), '-o', str(obj)],
                           check=True)
            objects.append(str(obj))
        extensions.append(Extension('foureditions.accelerators.' + m, [pyx], extra_objects=objects,
                                    include_dirs=[ROOT], extra_compile_args=CFLAGS,
                                    libraries=LIBRARIES.get(m, [])))
    for name, src in PURE:
        extensions.append(Extension(name, [src], extra_compile_args=CFLAGS))
    pure_packages = {name.rsplit('.', 1)[0]: os.path.dirname(src) for name, src in PURE}
    setup(packages=['foureditions.accelerators', *pure_packages],
          package_dir={'foureditions.accelerators': ROOT, **pure_packages},
          ext_modules=cythonize(extensions, language_level=3, quiet=True,
                                include_path=[str(_PKG.parent)]),
          script_args=script_args)
    for _name, src in PURE:
        src_path = _safe_pkg_path(Path(src))
        target_dir = _compiled_dir(src)
        target_dir.mkdir(parents=True, exist_ok=True)
        for existing in target_dir.glob(src_path.stem + '.cpython-*.so'):
            _safe_pkg_path(existing).unlink()
        for built in src_path.parent.glob(src_path.stem + '.cpython-*.so'):
            dest = _safe_pkg_path(target_dir / built.name)
            _safe_pkg_path(built).replace(dest)
        digest = hashlib.sha256(src_path.read_bytes()).hexdigest()
        seal = _safe_pkg_path(target_dir / (src_path.stem + '.compiled-sha256'))
        seal.write_text(digest + '\n', encoding='utf-8')
    hecho = compiled()
    print('compiled:', ', '.join(os.path.basename(f) for f in hecho) or '(none)')
    return 0 if len(hecho) == len(MODULES) + len(PURE) else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
