# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.config.paths')

from dataclasses import dataclass
import os
from pathlib import Path
import tomllib


@dataclass(frozen=True)
class Paths:
    home: Path
    data: Path
    editorial: Path
    outputs: Path
    cache: Path
    external: Path | None = None


def _checkout() -> Path | None:
    source = Path(__file__).resolve()
    # An installed wheel inside a venv stored under the repository must not
    # accidentally discover the enclosing developer checkout.
    if source.parents[2].name != 'src':
        return None
    candidate = source.parents[3]
    if (candidate / 'METHODOLOGY.md').is_file() and (candidate / 'fuentes').is_dir():
        return candidate
    # this project: its own layout file beside its own package
    if (candidate / 'workspace-layout.json').is_file() and \
            (candidate / 'src' / 'tipitaka_collation_engine').is_dir():
        return candidate
    return None


def load_paths(*, overrides=None, environ=None, config_file=None) -> Paths:
    """Precedence: explicit arguments > environment > TOML > documented defaults.

    Relative TOML paths are relative to that TOML, never the caller's directory.
    Legacy layouts retain one destination; no dual writes or implicit downloads.
    """
    overrides = overrides or {}
    environ = os.environ if environ is None else environ
    selected = config_file or environ.get('FOUREDITIONS_CONFIG')
    config = Path(selected).expanduser().resolve() if selected else None
    values = tomllib.loads(config.read_text()).get('paths', {}) if config else {}
    base = config.parent if config else Path.cwd()

    def choose(name, default):
        if name in overrides:
            return Path(overrides[name]).expanduser().resolve()
        env = environ.get('FOUREDITIONS_' + name.upper())
        if env:
            return Path(env).expanduser().resolve()
        if name in values:
            path = Path(values[name]).expanduser()
            return (path if path.is_absolute() else base / path).resolve()
        return default

    home = choose('home', _checkout())
    if home is None:
        home = Path(environ.get('XDG_DATA_HOME', Path.home() / '.local/share')) / 'foureditions'
    organized = (home / 'workspace-layout.json').is_file()
    return Paths(home, choose('data', home / 'data' if organized else home),
                 choose('editorial', home / 'editorial' if organized else home),
                 choose('outputs', home / 'outputs' if organized else home),
                 choose('cache', home / 'var'),
                 choose('external', None))
