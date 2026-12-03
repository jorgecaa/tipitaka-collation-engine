"""Build the workspace's VRI Latin XML from upstream's Devanagari master."""

import argparse
from datetime import datetime, timezone
import fcntl
import os
from pathlib import Path
import subprocess
import tempfile

from foureditions.config.runtime import workspace_root
from foureditions.sources import deva2latn

MASTER = 'deva master'
REFERENCE_DATE = '2024-08-26'
REFERENCE_COUNT = 217


def git(repo, *args, offline=False, input_bytes=None):
    env = os.environ | {'GIT_NO_LAZY_FETCH': '1'} if offline else None
    return subprocess.run(
        ['git', '-C', str(repo), *args],
        env=env, input=input_bytes, stdout=subprocess.PIPE, check=True,
    ).stdout


def checkout(repo, commit, offline, verify):
    if not (repo / '.git').exists():
        raise ValueError('Falta fuentes/vri. Ejecuta sh fuentes/prepara.sh.')
    if git(repo, 'status', '--porcelain', '--untracked-files=no', offline=offline):
        raise ValueError('Hay cambios locales en fuentes/vri.')
    if not offline:
        fetch_options = []
        if verify and git(repo, 'rev-parse', '--is-shallow-repository').strip() == b'true':
            fetch_options.append('--unshallow')
        git(repo, 'fetch', *fetch_options, 'origin', 'main')
    target = commit or ('HEAD' if offline else 'origin/main')
    revision = git(
        repo, 'rev-parse', '--verify', '--end-of-options', f'{target}^{{commit}}',
        offline=offline,
    ).decode().strip()
    git(repo, 'sparse-checkout', 'set', '--cone', MASTER, 'romn', offline=offline)
    git(repo, 'checkout', '--detach', revision, offline=offline)


def check_conversion(repo, offline):
    reference = git(
        repo, 'rev-list', '-1', f'--before={REFERENCE_DATE}', 'HEAD', '--', MASTER,
        offline=offline,
    ).decode().strip()
    if not reference:
        raise ValueError(f'Falta la revisión de {MASTER} anterior al {REFERENCE_DATE}.')

    latin = sorted((repo / 'romn').glob('*.xml'))
    if len(latin) != REFERENCE_COUNT:
        raise ValueError(f'romn contiene {len(latin)} XML. Se esperaban {REFERENCE_COUNT}.')

    tree = git(repo, 'ls-tree', '-z', f'{reference}:{MASTER}', offline=offline)
    blobs = {}
    for entry in tree.decode().split('\0'):
        if entry:
            metadata, name = entry.split('\t', 1)
            _, kind, oid = metadata.split()
            if kind == 'blob':
                blobs[name] = oid

    if not offline:
        # Fetch missing historical blobs together in a promisor clone.
        objects = ''.join(f'{blobs[p.name]}\n' for p in latin if p.name in blobs)
        checked = git(repo, 'cat-file', '--batch-check', offline=True,
                      input_bytes=objects.encode())
        missing = [line.split()[0] for line in checked.decode().splitlines()
                   if line.endswith(' missing')]
        if missing:
            git(repo, 'fetch', '--no-tags', '--no-write-fetch-head', 'origin', '--stdin',
                input_bytes=('\n'.join(missing) + '\n').encode())

    different = []
    for path in latin:
        oid = blobs.get(path.name)
        if oid is None or deva2latn.convert_bytes(
                git(repo, 'cat-file', 'blob', oid, offline=True)) != path.read_bytes():
            different.append(path.name)
    print(f'Comprobación de {reference}: {len(latin) - len(different)}/{len(latin)} idénticos.')
    if different:
        raise ValueError('Archivos distintos o ausentes: ' + ', '.join(different))


def link_targets(root, romn):
    folders = {}
    core = root / 'data/raw/vri-xml'
    extra = root / 'data/raw/vri-extra'
    for folder in (core, extra):
        links = {}
        for path in sorted(folder.iterdir()) if folder.exists() else ():
            if not path.is_symlink() or not path.name.endswith('.xml'):
                raise ValueError(f'Se esperaba un enlace XML en {path}.')
            target = Path('../../derived/vri-romn', path.name)
            old = Path('../../../fuentes/vri/romn', path.name)
            if path.readlink() not in (old, target):
                raise ValueError(f'Destino inesperado en {path}: {path.readlink()}')
            links[path.name] = target
        if folder == extra and not links:
            # A fresh parent checkout contains only the tracked core links.
            # The two m.nrf.xml volumes are linked from both directories.
            for path in sorted(romn.glob('*.xml')):
                if path.name not in folders[core] or path.name.endswith('m.nrf.xml'):
                    links[path.name] = Path('../../derived/vri-romn', path.name)
        if not links:
            raise ValueError(f'No hay enlaces VRI en {folder}.')
        folders[folder] = links
    return folders


def publish(replacements, archive):
    installed = []
    backups = []
    try:
        for source, destination in replacements:
            if destination.exists() or destination.is_symlink():
                backup = archive / destination.name
                destination.rename(backup)
                backups.append((backup, destination))
            source.rename(destination)
            installed.append((destination, source))
    except (OSError, KeyboardInterrupt):
        for destination, source in reversed(installed):
            destination.rename(source)
        for backup, destination in reversed(backups):
            backup.rename(destination)
        raise


def update(root, commit, offline, verify, trash):
    repo = root / 'fuentes/vri'
    checkout(repo, commit, offline, verify)
    if verify:
        check_conversion(repo, offline)

    folders = link_targets(root, repo / 'romn')
    names = sorted({name for links in folders.values() for name in links})
    master = repo / MASTER
    missing = [name for name in names if not (master / name).is_file()]
    if missing:
        raise ValueError(f'Archivos ausentes de {MASTER}: ' + ', '.join(missing))

    revision, date = git(repo, 'log', '-1', '--format=%H%n%cI', offline=offline).decode().splitlines()
    archive = Path(tempfile.mkdtemp(prefix='vri-update-', dir=trash))
    stage = archive / 'nueva'
    converted = stage / 'vri-romn'
    converted.mkdir(parents=True)
    for name in names:
        try:
            data = deva2latn.convert_bytes((master / name).read_bytes())
        except (UnicodeError, AttributeError) as error:
            raise ValueError(f'No se pudo convertir {name}: {error}') from error
        (converted / name).write_bytes(data)
    converted.joinpath('ORIGEN.txt').write_text(
        f'Fuente: VipassanaTech/tipitaka-xml\n'
        f'Commit: {revision}\n'
        f'Fecha del commit: {date}\n'
        f'Fecha de conversión (UTC): {datetime.now(timezone.utc).isoformat(timespec="seconds")}\n'
        f'Versión del conversor deva2latn: {deva2latn.VERSION}\n',
        encoding='utf-8',
    )

    replacements = [(converted, root / 'data/derived/vri-romn')]
    for folder, links in folders.items():
        if all((folder / name).is_symlink() and (folder / name).readlink() == target
               for name, target in links.items()):
            continue
        staged = stage / folder.name
        staged.mkdir()
        for name, target in links.items():
            (staged / name).symlink_to(target)
        replacements.append((staged, folder))
    publish(replacements, archive)
    print(f'{revision} ({date}): {len(names)} archivos y '
          f'{sum(map(len, folders.values()))} enlaces VRI.')


def main():
    parser = argparse.ArgumentParser(description='Actualiza la VRI latina desde deva master.')
    parser.add_argument('--commit', help='revisión de tipitaka-xml (por defecto origin/main)')
    parser.add_argument('--sin-traer', action='store_true',
                        help='sin acceso a la red (por defecto usa el HEAD local)')
    parser.add_argument('--comprueba', action='store_true',
                        help='exige que la conversión histórica coincida con los 217 XML de romn')
    args = parser.parse_args()
    root = Path(workspace_root())
    trash = root / '.trash'
    try:
        trash.mkdir(exist_ok=True)
        lock = os.open(trash, os.O_RDONLY | os.O_DIRECTORY)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX)
            update(root, args.commit, args.sin_traer, args.comprueba, trash)
        finally:
            os.close(lock)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'Error de actualización de la VRI: {error}\n')


if __name__ == '__main__':
    main()
