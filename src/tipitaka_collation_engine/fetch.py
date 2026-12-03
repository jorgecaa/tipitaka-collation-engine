"""Download and verify the pinned collation sources.

Every source is pinned in `sources.lock.json` by URL, commit and SHA-256.
The build does not depend on `../foureditions`: only on these downloads, the
local copy of the Cambodian text and the engine included in `src/`.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import urllib.request
import zipfile

from . import paths

LOCK = paths.ROOT / 'sources.lock.json'
LOCK_SN1 = paths.ROOT / 'sources-sn1.lock.json'
USER_AGENT = 'tipitaka-collation-engine/1.0 (+https://github.com/jorgecaa/foureditions)'


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def load_lock() -> dict:
    return json.loads(LOCK.read_text(encoding='utf-8'))


def _download(url: str, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + '.part')
    request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT})
    with urllib.request.urlopen(request, timeout=120) as response, tmp.open('wb') as fh:
        shutil.copyfileobj(response, fh)
    os.replace(tmp, dest)


def _verified(path: Path, expected: str) -> bool:
    return path.is_file() and sha256_file(path) == expected


def fetch(force: bool = False, offline: bool = False,
          lock_path: Path | None = None,
          manifest_name: str = 'provenance.json') -> dict:
    """Download missing or mismatching sources and return their provenance."""
    paths.configure()
    paths.ensure_dirs()
    lock = json.loads((lock_path or LOCK).read_text(encoding='utf-8'))
    cache = paths.DATA / 'cache'
    cache.mkdir(parents=True, exist_ok=True)
    records = []

    for source in lock['sources']:
        sid = source['id']
        if sid == 'ms' and source.get('manifest'):
            records.append(_fetch_ms(source, force=force, offline=offline))
            continue
        dest = paths.ROOT / (source.get('dest') or source.get('derived_dest'))
        expected = source['sha256']
        dest_sha = (source.get('derived_sha256') or source.get('member_sha256')
                    or source['sha256'])
        if not force and _verified(dest, dest_sha):
            records.append(_record(source, dest, 'already present', dest_sha))
            continue

        if sid == 'ke':
            local = paths.ROOT / source['local']
            if not local.is_file():
                raise FileNotFoundError(
                    f'missing local copy of the Cambodian text: {local}. '
                    'The Cambodian text is distributed free of charge by a Taipei group; '
                    'the working copy must be in data/local/khmer/.')
            if sha256_file(local) != expected:
                raise ValueError(f'SHA-256 of {local} does not match sources.lock.json')
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(local, dest)
            records.append(_record(source, dest, 'local copy', expected))
            continue

        if sid == 'gretil':
            archive = cache / 'gretil' / '2_pali.zip'
            if force or not _verified(archive, expected):
                if offline:
                    raise FileNotFoundError(f'missing {archive}; run without --offline')
                print(f'downloading {source["url"]}')
                _download(source['url'], archive)
            if sha256_file(archive) != expected:
                raise ValueError(f'SHA-256 of the GRETIL ZIP does not match: {archive}')
            member = source['archive_member']
            with zipfile.ZipFile(archive) as zf:
                data = zf.read(member)
            got = sha256_bytes(data)
            if got != source['member_sha256']:
                raise ValueError(f'SHA-256 of {member} does not match: {got}')
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            records.append(_record(source, dest, f'ZIP {archive.name}', source['member_sha256']))
            continue

        if sid == 'bjt' or source.get('derived_dest'):
            raw = cache / 'bjt' / Path(source['derived_dest']).name
            if force or not _verified(raw, expected):
                if offline:
                    raise FileNotFoundError(f'missing {raw}; run without --offline')
                print(f'downloading {source["url"]}')
                _download(source['url'], raw)
            if sha256_file(raw) != expected:
                raise ValueError(f'SHA-256 of the BJT source does not match: {raw}')
            _build_bjt_roman(raw, dest)
            got = sha256_file(dest)
            if got != source['derived_sha256']:
                raise ValueError(f'BJT transliteration does not reproduce the expected hash: {got}')
            records.append(_record(source, dest, 'download + transliteration',
                                   source['derived_sha256']))
            continue

        if offline:
            raise FileNotFoundError(f'missing {dest}; run without --offline')
        print(f'downloading {source["url"]}')
        _download(source['url'], dest)
        if sha256_file(dest) != expected:
            raise ValueError(f'SHA-256 of {dest} does not match sources.lock.json')
        records.append(_record(source, dest, 'download', expected))

    support = []
    for item in lock.get('support', []):
        src = paths.ROOT / item['local']
        dest = paths.ROOT / item['dest']
        if not src.is_file():
            raise FileNotFoundError(f'missing support file {src}')
        if sha256_file(src) != item['sha256']:
            raise ValueError(f'SHA-256 of {src} does not match sources.lock.json')
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        support.append({
            'local': item['local'],
            'dest': item['dest'],
            'sha256': item['sha256'],
            'bytes': dest.stat().st_size,
        })

    provenance = {
        'unit': lock.get('unit', lock.get('volume', '')),
        'volume': lock.get('volume'),
        'title': lock.get('title', ''),
        'units': lock.get('units'),
        'expected_units': lock.get('expected_units'),
        'retrieved': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'note': lock.get('note', ''),
        'sources': records,
        'support': support,
    }
    manifest = paths.DATA / 'manifests' / manifest_name
    manifest.write_text(json.dumps(provenance, ensure_ascii=False, indent=1) + '\n',
                        encoding='utf-8')
    print(f'provenance written to {manifest.relative_to(paths.ROOT)}')
    return provenance


def fetch_sn1(force: bool = False, offline: bool = False) -> dict:
    return fetch(force=force, offline=offline, lock_path=LOCK_SN1,
                 manifest_name='provenance-sn1.json')


def _fetch_ms(source: dict, force: bool, offline: bool) -> dict:
    manifest_path = paths.ROOT / source['manifest']
    lines = manifest_path.read_text(encoding='utf-8').splitlines()
    if sha256_file(manifest_path) != source['sha256']:
        raise ValueError(f'SHA-256 of {manifest_path} does not match sources-sn1.lock.json')
    root = paths.ROOT / source['dest_root']
    total = files = 0
    for line in lines:
        digest, _, rel = line.partition('  ')
        if not digest or not rel:
            continue
        dest = root / rel
        if force or not _verified(dest, digest):
            if offline:
                raise FileNotFoundError(f'missing {dest}; run without --offline')
            url = (f"https://raw.githubusercontent.com/suttacentral/bilara-data/"
                   f"{source['commit']}/{rel}")
            _download(url, dest)
        if sha256_file(dest) != digest:
            raise ValueError(f'SHA-256 of {dest} does not match the MS manifest')
        files += 1
        total += dest.stat().st_size
    print(f'Mahāsaṅgīti: {files} files, {total} bytes')
    return {
        'id': 'ms',
        'source_id': 'ms',
        'edition': 'ms',
        'siglum': source['siglum'],
        'name': source['name'],
        'url': f"https://github.com/suttacentral/bilara-data/tree/{source['commit']}",
        'commit': source['commit'],
        'commit_date': source.get('commit_date'),
        'sha256': source['sha256'],
        'bytes': total,
        'files': files,
        'dest': source['dest_root'],
        'locator': source.get('locator'),
        'license': source['license'],
        'obtained': 'manifest',
    }


def _record(source: dict, dest: Path, how: str, file_sha: str) -> dict:
    return {
        'id': source['edition'],
        'source_id': source['id'],
        'edition': source['edition'],
        'siglum': source['siglum'],
        'name': source['name'],
        'url': source.get('url') or source.get('local'),
        'commit': source.get('commit'),
        'commit_date': source.get('commit_date'),
        'sha256': file_sha,
        'source_sha256': source['sha256'],
        'bytes': dest.stat().st_size,
        'dest': str(dest.relative_to(paths.ROOT)),
        'locator': source.get('locator'),
        'license': source['license'],
        'obtained': how,
    }


def _build_bjt_roman(raw: Path, dest: Path) -> None:
    """Transliterate the BJT Sinhala JSON into the roman format read by the engine."""
    from foureditions.sources.pali_script import to_roman

    keys = ('type', 'level', 'noAudio')

    def entry(e: dict) -> dict:
        out = {k: e[k] for k in keys if k in e}
        out['text'] = to_roman(e.get('text', ''))
        return out

    source = json.loads(raw.read_text(encoding='utf-8'))
    book = {'filename': source.get('filename', raw.stem), 'pages': []}
    for page in source.get('pages', []):
        pali = page.get('pali') or {}
        entries = [entry(e) for e in pali.get('entries', [])]
        notes = [entry(e) for e in pali.get('footnotes', [])]
        if not entries and not notes:
            continue
        book['pages'].append({
            'pageNum': page.get('pageNum'),
            'entries': entries,
            'footnotes': notes,
        })
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(book, ensure_ascii=False, separators=(',', ':')),
                    encoding='utf-8')
