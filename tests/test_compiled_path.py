"""All that the collation runs is compiled by Cython, and the kernels say what the patterns say."""
import ast
import os
import random
import subprocess
import sys
from pathlib import Path

import pytest

from foureditions.cli import build_cython

SRC = Path(build_cython.__file__).resolve().parents[2]
#: what the regeneration can reach and does not collate: what loads and compiles the rest, the
#: reviewer's tools and the web
LEFT_OUT = {'foureditions.accelerators.pure', 'foureditions.cli.build_cython', 'foureditions.rendering.ocr_pts'}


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


def test_the_source_of_a_compiled_module_does_not_run():
    """The compiled copy is loaded in its place, and from outside it is the `.py`."""
    if build_cython.not_compiled():
        pytest.skip('run `make cython` to compile Cython accelerators')
    code = ("import importlib, types; from foureditions.cli import build_cython as b\n"
            "from foureditions.accelerators.pure import BY_ITSELF\n"
            "m = {n: importlib.import_module(n) for n, _ in b.PURE if n not in BY_ITSELF}\n"
            "for n, x in m.items():\n"
            "    assert x.__file__ == x.__spec__.origin and x.__file__.endswith('.py'), n\n"
            "    assert not [f for f in vars(x).values() if type(f) is types.FunctionType and f.__module__ == n], n\n")
    subprocess.run([sys.executable, '-c', code], check=True, env=dict(os.environ, PYTHONPATH=str(SRC)))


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


def test_everything_is_compiled_for_avx2():
    """Jorge, 2026-12-26: always AVX2, and written in the code."""
    assert '-mavx2' in build_cython.CFLAGS
    if build_cython.not_compiled():
        pytest.skip('not compiled here')
    assert build_cython.flags_current()


def test_the_text_kernels_give_what_the_libraries_give():
    import html
    import re
    from xml.sax import saxutils
    from foureditions.alignment import elementary as e
    r = random.Random(5)
    for alphabet in ('aāiīṃṅñṭk 123_\'"<>&\n\t\r…°ᵉ²٣', 'pts-vl2ri1٣A', '12٣-²a'):
        for _ in range(4000):
            t = ''.join(r.choice(alphabet) for _ in range(r.randrange(12)))
            m = re.fullmatch(r'([a-z]+)-vl\d*', t)
            assert e.only_letters(t) == re.sub(r'[\W\d_]+', '', t)
            assert e.apparatus_key(t) == (m.end(1) if m else 0)
            assert e.is_number(t) == bool(re.fullmatch(r'\d+-?', t))
            assert e.escape(t) == saxutils.escape(t) and e.quoteattr(t) == saxutils.quoteattr(t)
            assert e.unescape(e.escape(t)) == html.unescape(saxutils.escape(t))


def test_the_walk_over_the_xml_is_the_one_of_python(monkeypatch):
    from foureditions.apparatus import collated
    r = random.Random(11)
    pieces = ('<p rend="bodytext" n="3">', '</p>', '<pb ed="P" n="1.0002" />', '<pb ed="V" n="1.3" />',
              '<hi rend="bold">', '</hi>', '<note>sī. evaṃ</note>', '<head rend="chapter">', '</head>', ' ', '\n',
              'evaṃ', ' me', ' sutaṃ,', '‘‘bho', '…pe…', ' 12.')
    for _ in range(500):
        raw = ''.join(r.choice(pieces) for _ in range(r.randrange(60)))
        monkeypatch.setattr(collated, 'XML_IN_C', True)
        kernel = collated.walk(raw)
        monkeypatch.setattr(collated, 'XML_IN_C', False)
        assert repr(kernel) == repr(collated.walk(raw))


def test_the_letters_around_a_place_are_those_of_the_whole_text():
    from foureditions.verification import verify as v
    r = random.Random(2)
    words = ['evaṃ', 'me', 'sutaṃ', '…', 'saṅgho', 'n', 'pe', '12', 'bhikkhūnaṃ', 'ca']
    for _ in range(500):
        ws = [r.choice(words) for _ in range(r.randrange(200))]
        full = v.letters(''.join(ws))
        assert v._letters_before(ws, 60)[-60:] == full[-60:]
        assert v._letters_after(ws, 60)[:60] == full[:60]


def test_the_dictionary_is_read_from_memory(tmp_path, monkeypatch):
    """The copy is of that very file: another one in its place is neither read nor overwritten."""
    from foureditions.config import ram
    shm, disk = tmp_path / 'shm', tmp_path / 'dpd.db'
    shm.mkdir()
    disk.write_bytes(os.urandom(100_000))
    monkeypatch.setattr(ram, 'SHM', str(shm))
    monkeypatch.setattr(ram, 'RESERVE', 0)
    monkeypatch.setattr(ram, 'in_memory', lambda p: str(p).startswith(str(shm)))
    first = ram.dictionary(str(disk))
    assert first == str(shm / 'dpd.db') and Path(first).read_bytes() == disk.read_bytes()
    assert ram.dictionary(str(disk)) == first == ram.dictionary(first)
    old = disk.read_bytes()
    disk.write_bytes(os.urandom(100_000))
    second = ram.dictionary(str(disk))
    assert second != first and Path(second).read_bytes() == disk.read_bytes()
    assert Path(first).read_bytes() == old and len(list(shm.iterdir())) == 2
    monkeypatch.setattr(ram, 'RESERVE', 1 << 60)
    disk.write_bytes(os.urandom(100_000))
    assert ram.dictionary(str(disk)) == str(disk)          # no memory: from disk, and it is said


def test_the_six_editions_are_loaded_into_memory():
    from foureditions.config import ram
    files = ram.edition_files()
    if not files['Bᵉ']:
        pytest.skip('sources not fetched')
    assert set(files) == {'Bᵉ', 'Sᵉ', 'Kᵉ', 'Cᵉ', 'Mᵉ', 'Eᵉ'} and all(files.values())
    loaded = ram.load_editions()
    assert {e: n for e, (n, _, _) in loaded.items()} == {e: len(v) for e, v in files.items()}
    assert all(size == sum(os.path.getsize(p) for p in files[e]) for e, (_, size, _) in loaded.items())


def test_what_a_run_keeps_is_made_once(tmp_path, monkeypatch):
    from foureditions.config.runtime import kept_in_run
    made = []
    make = lambda: made.append(1) or {'a': 1}
    monkeypatch.delenv('COLACIONADA_VUELTAS', raising=False)
    assert kept_in_run('x', make) == {'a': 1} and len(made) == 1
    monkeypatch.setenv('COLACIONADA_VUELTAS', str(tmp_path))
    assert [kept_in_run('x', make) for _ in range(3)] == [{'a': 1}] * 3 and len(made) == 2
