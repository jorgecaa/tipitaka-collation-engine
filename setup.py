"""Compiles the bundled sandhi splitter; the rest of the metadata is in pyproject.toml."""
from Cython.Build import cythonize
from setuptools import Extension, setup

ROOT = 'src/sandhi_engine'
setup(ext_modules=cythonize([Extension(
    'sandhi_engine.sandhi_c',
    [f'{ROOT}/sandhi_c.pyx'] + [f'{ROOT}/csrc/{name}.c' for name in
                                ('util', 'art', 'uni', 'gen', 'feat', 'model', 'api')],
    include_dirs=[f'{ROOT}/csrc'],
    extra_compile_args=['-O2', '-std=gnu11', '-mavx2'],
    libraries=['m'],
)], language_level=3, include_path=[ROOT]))
