"""All that the collation runs is compiled by Cython, and the kernels say what the patterns say."""
import ast
import random
from pathlib import Path

import pytest

from foureditions.cli import build_cython

SRC = Path(build_cython.__file__).resolve().parents[2]
#: what the regeneration can reach and does not collate: what loads and compiles the rest, folders,
#: the reviewer's tools and the web
LEFT_OUT = {'foureditions.accelerators.pure', 'foureditions.cli.build_cython', 'foureditions.config.runtime',
            'foureditions.config.paths', 'foureditions.rendering.ocr_pts'}


def _file(name: str) -> Path:
    return SRC / (name.replace('.', '/') + '.py')


def _imports(name: str) -> set:
    out = set()
    for node in ast.walk(ast.parse(_file(name).read_text(encoding='utf-8'))):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            out |= {f'{node.module}.{a.name}' for a in node.names} | {node.module}
    return {x for x in out if x.startswith('foureditions.') and _file(x).is_file()}


def test_every_module_the_regeneration_reaches_is_compiled():
    compiled, seen, left = {n for n, _ in build_cython.PURE}, set(), ['foureditions.apparatus.collated']
    while left:
        for name in _imports(left.pop()) - seen:
            seen.add(name)
            left.append(name)
    assert not sorted(x for x in seen - compiled - LEFT_OUT if x.split('.')[1] not in ('review', 'web', '_vendor'))


def _texts():
    r = random.Random(5)
    words = ['niṭṭhitaṃ', 'samattā', 'paṭhamaṃ', 'dutiyo', 'ti attho', 'xiv', 'ccxxiii', 'cid', 'vīsatimaṃ', '[12, 3]',
             'Niṭṭhitā', '²', '__', 'iv2', '2iv', 'dhammo', 'vi', 'puñña3', '║']
    for _ in range(20000):
        yield ''.join(r.choice('aiīuṃñt vxclmdIXVİıſK.,-12٣²_*#[]{}║~\n fwqz\u0303') for _ in range(r.randint(1, 30)))
        yield r.choice(['', ' ', '.', '1 ', '_', '\n']).join(r.choice(words) for _ in range(r.randint(1, 6))) \
            + r.choice(['', '.', ' 12.', '\n', '_', '²'])


def test_the_kernel_finds_the_signals_the_patterns_find():
    from foureditions.verification import corruption
    if corruption._signals_fast is None:
        pytest.skip('run `make cython` to compile Cython accelerators')
    for t in _texts():
        assert corruption._review_fast(t) == corruption._review_by_patterns(t), t


def test_the_closing_word_is_the_one_the_pattern_finds(monkeypatch):
    from foureditions.sources import layout_kinds
    if layout_kinds._signals_fast is None:
        pytest.skip('run `make cython` to compile Cython accelerators')
    texts = list(_texts())
    fast = [layout_kinds.is_colophon(t) for t in texts]
    monkeypatch.setattr(layout_kinds, '_signals_fast', None)
    assert fast == [layout_kinds.is_colophon(t) for t in texts]
    assert any(fast) and not all(fast)
