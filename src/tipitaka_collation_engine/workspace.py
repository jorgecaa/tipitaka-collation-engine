"""Prepare the minimal workspace understood by the copied engine."""
from __future__ import annotations

import hashlib
import json
import lzma
import os
import shutil

from . import paths

UNITS = paths.DATA / 'units' / 'sn56.json'
UNITS_SN1 = paths.DATA / 'units' / 'sn1.json'
UNITS_FULL = paths.DATA / 'units' / 'tipitaka.json'
DERIVED = paths.DATA / 'derived' / 'foureditions.json'


def prepare_table(units_path=None) -> list[dict]:
    """Publish the reduced unit table used by the engine."""
    rows = json.loads((units_path or UNITS).read_text(encoding='utf-8'))
    DERIVED.parent.mkdir(parents=True, exist_ok=True)
    DERIVED.write_text(json.dumps(rows, ensure_ascii=False, indent=1) + '\n',
                       encoding='utf-8')
    return rows


INDEX_SHA256 = '5dff791f2cb8e9f49b93ce698858baf36bdb0b8da74051067b3f979cd698bd5a'


def prepare_full() -> None:
    """Put in `data/derived` what the full collation reads: the complete unit table
    (the small builds leave their own there) and the search index, unpacked."""
    DERIVED.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(UNITS_FULL, DERIVED)
    # the engine reads this one from a fixed place
    shutil.copyfile(paths.DATA / 'support' / 'dop-errores.json',
                    paths.DATA / 'derived' / 'dop-errores.json')
    index = paths.DATA / 'derived' / 'peyyala-fts.sqlite'
    if index.is_file():
        with index.open('rb') as fh:
            if hashlib.file_digest(fh, 'sha256').hexdigest() == INDEX_SHA256:
                return
    part = index.with_suffix('.part')
    with lzma.open(paths.DATA / 'support' / 'peyyala-fts.sqlite.xz') as src, \
            part.open('wb') as out:
        shutil.copyfileobj(src, out, 1 << 20)
    with part.open('rb') as fh:
        if hashlib.file_digest(fh, 'sha256').hexdigest() != INDEX_SHA256:
            part.unlink()
            raise ValueError('data/support/peyyala-fts.sqlite.xz is damaged')
    os.replace(part, index)


def configure_engine(volume: str = 'sn56') -> None:
    """Limit the engine to the downloaded GRETIL volume and clear caches.

    The standalone build includes only the volume under test, not the 56 volumes the full
    project enumerates. `gretil.FILES` is reduced before `pts.books()` walks it;
    the text and the rules do not change.
    """
    paths.configure()
    from foureditions.sources import gretil, pts

    if volume == 'sn1':
        gretil.FILES = {'SN I': '3_samyu/samyu1ou'}
    else:
        gretil.FILES = {'SN V': '3_samyu/samyu5ou'}
    gretil.TRANSCRIBED = ()
    gretil.page_numbers.cache_clear()
    gretil.reviewed.cache_clear()
    gretil.corrections.cache_clear()
    pts._BOOK_TABLE.clear()


def load_units() -> list[dict]:
    return json.loads(DERIVED.read_text(encoding='utf-8'))
