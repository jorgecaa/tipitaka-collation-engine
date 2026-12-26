"""The full collation needs the Digital Pāḷi Dictionary (`dpd.db`): stop without it."""
from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import sys

VERSION = 'v0.4.20261124'
URL = ('https://github.com/digitalpalidictionary/dpd-db/releases/download/'
       f'{VERSION}/dpd.db.tar.xz')


def _candidates(home: Path) -> list[Path]:
    chosen = os.environ.get('FOUREDITIONS_DPD')
    if chosen:
        return [Path(chosen).expanduser().resolve()]
    out = []
    if os.environ.get('FOUREDITIONS_CONFIG'):
        from foureditions.config.runtime import resource_path
        configured = resource_path('dpd')
        if configured:
            out.append(Path(configured))
    return out + [home / 'data' / 'dpd' / 'dpd.db', Path('/dev/shm/dpd.db')]


def _problem(path: Path) -> tuple[str, str]:
    """(what is wrong, release version); the first is '' when the file can be used."""
    if not path.is_file():
        return 'not found', ''
    if not path.stat().st_size:
        return 'the file is empty', ''
    try:
        con = sqlite3.connect(f'{path.resolve().as_uri()}?mode=ro&immutable=1', uri=True)
        try:
            if not con.execute("SELECT 1 FROM lookup WHERE lookup_key = 'cittassa'").fetchone():
                return 'the dictionary is incomplete', ''
            con.execute('SELECT lemma_1, grammar, construction FROM dpd_headwords LIMIT 1')
            row = con.execute("SELECT value FROM db_info "
                              "WHERE key = 'dpd_release_version'").fetchone()
        finally:
            con.close()
    except sqlite3.Error as error:
        return f'cannot be read ({error})', ''
    return '', str(row[0]) if row else 'unknown'


def _alert(home: Path, checked: list[tuple[Path, str]]) -> str:
    target = home / 'data' / 'dpd'
    bar = '=' * 72
    places = '\n'.join(f'    {path}\n      -> {why}' for path, why in checked)
    return f"""
{bar}
  STOPPED: the dictionary file dpd.db is missing or cannot be used
{bar}

The collation uses the Digital Pāḷi Dictionary (DPD) to divide compound
words. Without it some readings would be printed differently, so the
collation does not start.

Looked in:
{places}

What to do:

  1. Download version {VERSION} (about 171 MB):
       {URL}

  2. Unpack it in the project (it takes about 2.3 GB):
       mkdir -p "{target}"
       tar -xJf dpd.db.tar.xz -C "{target}"

  3. Check that this file now exists:
       {target / 'dpd.db'}

  4. Run the same command again.

Already have dpd.db? Give its location instead:
       export FOUREDITIONS_DPD=/path/to/dpd.db

DPD is by Bodhirasa Bhikkhu, licence CC BY-NC-SA 4.0 (no commercial use).
{bar}
"""


def require(home: Path) -> bool:
    """Find a usable `dpd.db` and give its path to the engine, or print the alert."""
    checked = []
    for path in _candidates(home):
        problem, version = _problem(path)
        if problem:
            checked.append((path, problem))
            continue
        os.environ['FOUREDITIONS_DPD'] = str(path)
        from foureditions.config import ram
        ram.dictionary(str(path))         # copied before the workers start; they read that copy
        print(f'DPD {version}: {path}', file=sys.stderr)
        if version != VERSION:
            print(f'WARNING: this project was tested with DPD {VERSION}; another '
                  'version can change the result.', file=sys.stderr)
        return True
    print(_alert(home, checked), file=sys.stderr)
    return False
