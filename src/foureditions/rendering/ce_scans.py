#!/usr/bin/env python3
"""ce_scans — the printed page of the Buddha Jayanti (Cᵉ) behind a location of its text.

    from foureditions.rendering import ce_scans
    ce_scans.page('an-3:264')            # the path of the page's image on this machine
    python3 -m foureditions.rendering.ce_scans an-3:264 dn-1:2

`facsimile` already turns a key into an address with the rules of `escaneos.json` (one per file
of the corpus: the book on pitaka.lk, the prefix of its images and the offset between the printed
page and the image). This adds what the reader's server does with it (tipitaka.app-2.0,
`server/editionscans/editionscans.go`): the page is fetched from pitaka.lk once and kept.

It looks, in this order, in the folder of scans declared for this machine
(`FOUREDITIONS_SCANS_BJT` or `escaneos.local.json`), in the cache (`data/cache/escaneos-bjt/`,
ignored by git) and on pitaka.lk. Both folders have the layout of `facsimile`:
`<book>/<prefix><image>.jpg`. One page is asked for at a time, and only when it is needed: this
is no copier of the edition. Nothing in the collation reads the scans.

Stdlib only.
"""
from __future__ import annotations

import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import unquote, urlsplit

from foureditions.config.runtime import load_paths
from foureditions.rendering import facsimile

#: the largest image accepted; the pages are about 40-150 KB
MAX_IMAGE = 8 << 20
TIMEOUT = 30
USER_AGENT = 'ce-scans/1.0'


class ScanError(Exception):
    """A page without an image: no rule for it, not on pitaka.lk, or pitaka.lk not reachable."""


def cache_dir() -> Path:
    return Path(load_paths().data) / 'cache' / 'escaneos-bjt'


def key(location: str) -> str:
    """The facsimile key of `an-3:264` (the locator of `bjt.at`) or of `bjt:an-3:264`."""
    out = location if location.startswith('bjt:') else 'bjt:' + location
    if facsimile.parse(out)['edicion'] != 'bjt':
        raise facsimile.FacsimileKeyError(f'no es una clave de Cᵉ: {location!r}')
    return out


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as answer:
            body = answer.read(MAX_IMAGE + 1)
    except urllib.error.HTTPError as e:
        raise ScanError(f'{url} respondió {e.code}') from e
    except OSError as e:
        raise ScanError(f'no se pudo leer {url}: {e}') from e
    # a site may answer 200 with a page of its own: only a whole JPEG is kept
    if len(body) > MAX_IMAGE or not body.startswith(b'\xff\xd8\xff'):
        raise ScanError(f'{url} no devolvió una imagen JPEG')
    return body


def page(location: str, offline: bool = False) -> Path:
    """The image of that page on this machine, fetched the first time. `ScanError` if there is none."""
    there = facsimile.state(key(location))
    if there['estado'] == 'local':
        return Path(unquote(urlsplit(there['uri']).path))
    if there['estado'] != 'url':
        raise ScanError(f'{location}: {there["motivo"]}')
    book, name = urlsplit(there['uri']).path.split('/')[-2:]
    kept = cache_dir() / unquote(book) / unquote(name)
    if kept.is_file():
        return kept
    if offline:
        raise ScanError(f'{location}: no está guardada en {cache_dir()}')
    body = _fetch(there['uri'])
    kept.parent.mkdir(parents=True, exist_ok=True)
    part = kept.with_name(f'{kept.name}.{os.getpid()}.part')
    part.write_bytes(body)
    os.replace(part, kept)
    return kept


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(description='Trae la imagen de una página impresa de Cᵉ y dice dónde está.')
    parser.add_argument('pagina', nargs='+', help='archivo:página, como an-3:264')
    parser.add_argument('--offline', action='store_true', help='solo lo ya guardado; no usa la red')
    args = parser.parse_args(argv)
    failed = 0
    for location in args.pagina:
        try:
            print(page(location, offline=args.offline))
        except (ScanError, facsimile.FacsimileKeyError) as e:
            print(f'{location}: {e}', file=sys.stderr)
            failed = 1
    return failed


if __name__ == '__main__':
    raise SystemExit(main())
