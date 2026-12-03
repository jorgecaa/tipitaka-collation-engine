"""Bundled sandhi splitter: always this copy, never one installed elsewhere."""
from pathlib import Path

DATA = Path(__file__).resolve().parent / 'data'
FILES = ('manifest.txt', 'corpus.bin', 'extra.bin', 'freqs.bin',
         'lexicon.bin', 'model.bin', 'rules.bin')


def load():
    """Open the engine. A missing part is an error: without it the variants change."""
    missing = [name for name in FILES if not (DATA / name).is_file()]
    if missing:
        raise RuntimeError('sandhi splitter: missing data files in '
                           f'{DATA}: {", ".join(missing)}')
    try:
        from .sandhi_c import Sandhi
    except ImportError as error:
        raise RuntimeError(
            'sandhi splitter is not compiled for this Python; run '
            '`python -m pip install -e .` (needs a C compiler)') from error
    return Sandhi(str(DATA))
