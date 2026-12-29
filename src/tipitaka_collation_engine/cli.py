"""CLI: fetch, build, check, all, sn1, sn1-full, clean."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

from . import __version__, collation, dpd, fetch, paths, report, resources, tei, volume, workspace

TEI = 'http://www.tei-c.org/ns/1.0'


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog='python -m tipitaka_collation_engine',
        description='Six-edition Tipiṭaka collation engine: one sutta, SN I or all 61 XML files.')
    parser.add_argument('--version', action='version', version=__version__)
    sub = parser.add_subparsers(dest='command', required=True)

    p_fetch = sub.add_parser('fetch', help='download and verify the sources')
    p_fetch.add_argument('--force', action='store_true', help='download everything again')
    p_fetch.add_argument('--offline', action='store_true', help='do not use the network')

    sub.add_parser('build', help='collate and write build/')
    sub.add_parser('check', help='verify the XML and the counts')
    sub.add_parser('all', help='fetch + build + check')
    p_sn1 = sub.add_parser('sn1', help='fetch + collate the whole SN I volume + check')
    p_sn1.add_argument('--force', action='store_true', help='download everything again')
    p_sn1.add_argument('--offline', action='store_true', help='do not use the network')
    p_sn1.add_argument('--limit', type=int, help='collate only the first N units')
    p_sn1.add_argument('--sample', default='SN 1.20', help='unit whose engine trace is published')
    p_check_sn1 = sub.add_parser('check-sn1', help='verify the SN I tables')
    p_check_sn1.add_argument('--limit', type=int, help='expected number of units')
    p_sn1_full = sub.add_parser(
        'sn1-full', help='generate the complete SN I XML with the full engine')
    p_sn1_full.add_argument('--home', default='../foureditions',
                            help='full Four Editions workspace (default: ../foureditions)')
    p_sn1_full.add_argument('--output', default='build/sn1-full',
                            help='output directory (default: build/sn1-full)')
    p_regen = sub.add_parser(
        'regenerate', help='run full Tipiṭaka XML collation with verification rounds')
    p_regen.add_argument('volumes', nargs='*',
                         help='VRI volume file stems (e.g. s0103m s0202m); omit with --all')
    p_regen.add_argument('--all', action='store_true',
                         help='run full verification rounds and post-marking pipeline')
    p_regen.add_argument('--files', help='comma-separated volume stems to rebuild with --all')
    p_regen.add_argument('--unit', help='collate a single unit id')
    p_regen.add_argument('--output', default='build/collated',
                         help='output directory (default: build/collated)')
    p_regen.add_argument('--home', default=str(paths.ROOT),
                         help='workspace root (default: this repository)')
    p_regen.add_argument('--progress', action='store_true', help='print progress on stderr')
    p_regen.add_argument('--force', action='store_true', help='regenerate even if unchanged')
    p_regen.add_argument('--no-review', action='store_true', help='skip reviewer')
    p_regen.add_argument('--no-filter', action='store_true', help='skip truth-verification rounds')
    p_regen.add_argument('--no-mark', action='store_true', help='skip final XML attribute marking')
    p_regen.add_argument('--with-subvariants', action='store_true', help='include apparatus reports')
    p_regen.add_argument('--review-all', action='store_true', help='ignore cached reviewer verdicts')
    p_regen.add_argument('--no-cache', action='store_true',
                         help='disable collation and inter-round caches (run from scratch)')
    sub.add_parser('clean', help='remove only what the program can make again')

    args = parser.parse_args(argv)
    if args.command in ('build', 'all', 'sn1', 'sn1-full', 'regenerate'):
        limits = resources.apply()
        if args.command == 'regenerate':
            print(f"resources: {limits['cores']} cores in use, {limits['free_cores']} left free, "
                  f"{limits['workers']} workers, low priority", file=sys.stderr, flush=True)
            if limits['memory_short']:
                print('WARNING: little memory available for three workers; close other programs '
                      'if the run is stopped by the system', file=sys.stderr, flush=True)
    if args.command == 'fetch':
        _do_fetch(args.force, args.offline)
        return 0
    if args.command == 'build':
        _do_build()
        return 0
    if args.command == 'check':
        return _do_check()
    if args.command == 'all':
        _do_fetch(False, False)
        _do_build()
        return _do_check()
    if args.command == 'sn1':
        fetch.fetch_sn1(force=args.force, offline=args.offline)
        volume.build(limit=args.limit, sample=args.sample)
        return _do_check_sn1(limit=args.limit)
    if args.command == 'check-sn1':
        return _do_check_sn1(limit=args.limit)
    if args.command == 'sn1-full':
        return _do_sn1_full(args.home, args.output)
    if args.command == 'regenerate':
        return _do_regenerate(args)
    if args.command == 'clean':
        _do_clean()
        return 0
    parser.error('unknown command')
    return 2


def _do_fetch(force: bool, offline: bool) -> None:
    provenance = fetch.fetch(force=force, offline=offline)
    print(json.dumps({
        'sources': len(provenance['sources']),
        'support': len(provenance['support']),
        'manifest': paths.display(paths.DATA / 'manifests' / 'provenance.json'),
    }, ensure_ascii=False, indent=2))


def _do_build() -> None:
    paths.configure()
    workspace.prepare_table()
    workspace.configure_engine()
    provenance_path = paths.DATA / 'manifests' / 'provenance.json'
    if not provenance_path.is_file():
        raise SystemExit(
            'missing data/manifests/provenance.json; '
            'run `python -m tipitaka_collation_engine fetch`')
    provenance = json.loads(provenance_path.read_text(encoding='utf-8'))

    from foureditions.config import ram
    ram.load_editions()
    result = collation.run()
    report.reset()
    tei_info = tei.write(result, provenance, paths.BUILD / 'sn56.11.xml')
    summary = report.publish(result, provenance, tei_info)
    print(json.dumps(summary, ensure_ascii=False, indent=2))


def _do_check() -> int:
    xml_path = paths.BUILD / 'sn56.11.xml'
    if not xml_path.is_file():
        print('missing build/sn56.11.xml; run `python -m tipitaka_collation_engine build`',
              file=sys.stderr)
        return 1
    tree = ET.parse(xml_path)
    root = tree.getroot()
    apps = root.findall(f'.//{{{TEI}}}app')
    rdgs = root.findall(f'.//{{{TEI}}}rdg')
    witnesses = root.findall(f'.//{{{TEI}}}listWit/{{{TEI}}}witness')
    ids = {w.get('{http://www.w3.org/XML/1998/namespace}id') for w in witnesses}
    expected = {'Be', 'Se', 'Ke', 'Ee', 'Ce', 'Ms'}
    problems = []
    if len(witnesses) != 6:
        problems.append(f'witnesses: {len(witnesses)} (expected 6)')
    if ids != expected:
        problems.append(f'witness xml:id: {sorted(ids)}')
    if not apps:
        problems.append('the XML has no <app>')
    if not rdgs:
        problems.append('the XML has no <rdg>')
    paragraph = root.find(f'.//{{{TEI}}}body/{{{TEI}}}div/{{{TEI}}}p')
    base = _base_text(paragraph) if paragraph is not None else ''
    actual = {
        'base_words': len(re.findall(r'\S+', base)),
        'apparatus': len(apps),
        'readings': len(rdgs),
    }
    expected = _expected_counts(paths.ROOT / 'sources.lock.json')
    for key in ('base_words', 'apparatus', 'readings'):
        if key in expected and actual[key] != expected[key]:
            problems.append(f'{key}: {actual[key]} (expected {expected[key]})')
    if problems:
        print('\n'.join(problems), file=sys.stderr)
        return 1
    print(json.dumps({
        'xml': paths.display(xml_path),
        **actual,
        'witnesses': sorted(ids),
    }, ensure_ascii=False, indent=2))
    return 0


def _expected_counts(path) -> dict:
    """Counts pinned in the lock for this target, if any."""
    try:
        lock = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    expected = lock.get('expected')
    return expected if isinstance(expected, dict) else {}


def _do_check_sn1(limit: int | None = None) -> int:
    import csv

    out = paths.BUILD / 'sn1'
    tables = {}
    for name in ('units.tsv', '04-variants.tsv'):
        if not (out / name).is_file():
            print(f'missing build/sn1/{name}; run `python -m tipitaka_collation_engine sn1`',
                  file=sys.stderr)
            return 1
        with (out / name).open(encoding='utf-8', newline='') as fh:
            tables[name] = list(csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE))
    units, variants = tables['units.tsv'], tables['04-variants.tsv']
    lock = json.loads((paths.ROOT / 'sources-sn1.lock.json').read_text(encoding='utf-8'))
    problems = []
    expected_units = limit or lock.get('expected_units')
    if expected_units and len(units) != int(expected_units):
        problems.append(f'units: {len(units)} (expected {expected_units})')
    errors = [row for row in units if row.get('status') == 'error']
    if errors:
        problems.append(f'{len(errors)} unit(s) failed; see units.tsv')
    if sum(int(row['variants']) for row in units) != len(variants):
        problems.append('units.tsv and 04-variants.tsv do not agree')
    expected = _expected_counts(paths.ROOT / 'sources-sn1.lock.json')
    if limit is None and 'variants' in expected and len(variants) != expected['variants']:
        problems.append(f"variants: {len(variants)} (expected {expected['variants']})")
    witnesses = [s for s in ('Be', 'Se', 'Ke', 'Ee', 'Ce', 'Ms') if variants and s in variants[0]]
    if len(witnesses) != 6:
        problems.append(f'witnesses: {witnesses}')
    if problems:
        print('\n'.join(problems), file=sys.stderr)
        return 1
    print(json.dumps({'table': paths.display(out / '04-variants.tsv'), 'units': len(units),
                      'variants': len(variants), 'witnesses': witnesses},
                     ensure_ascii=False, indent=2))
    return 0


def _do_sn1_full(home: str, output: str) -> int:
    """Generate the complete SN I XML with the full Four Editions engine."""
    home_path = Path(home)
    if not home_path.is_absolute():
        home_path = (paths.ROOT / home_path).resolve()
    out_path = Path(output)
    if not out_path.is_absolute():
        out_path = (paths.ROOT / out_path).resolve()
    if not (home_path / 'workspace-layout.json').is_file():
        print(f'missing full workspace: {home_path}', file=sys.stderr)
        return 1
    if not dpd.require(home_path):
        return 2
    out_path.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env['FOUREDITIONS_HOME'] = str(home_path)
    env['COLACIONADA_DESTINO'] = str(out_path)
    env['PYTHONPATH'] = str(paths.SRC) + (
        os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    env.setdefault('PYTHONDONTWRITEBYTECODE', '1')
    result = subprocess.run(
        [sys.executable, '-m', 'foureditions.apparatus.collated', 's0301m'],
        cwd=str(paths.ROOT), env=env, stdout=subprocess.DEVNULL)
    if result.returncode:
        return result.returncode
    xml_path = out_path / 's0301m.mul.xml'
    if not xml_path.is_file():
        print(f'full engine did not write {xml_path}', file=sys.stderr)
        return 1
    root = ET.parse(xml_path).getroot()

    def tag(element) -> str:
        return element.tag.split('}')[-1] if isinstance(element.tag, str) else ''

    print(json.dumps({
        'xml': paths.display(xml_path),
        'apps': sum(1 for element in root.iter() if tag(element) == 'app'),
        'readings': sum(1 for element in root.iter() if tag(element) == 'rdg'),
    }, ensure_ascii=False, indent=2))
    return 0


def _do_regenerate(args) -> int:
    """Run full Tipiṭaka XML regeneration with verification rounds and post-marking."""
    home_path = Path(args.home)
    if not home_path.is_absolute():
        home_path = (paths.ROOT / home_path).resolve()
    out_path = Path(args.output)
    if not out_path.is_absolute():
        out_path = (paths.ROOT / out_path).resolve()
    if not (home_path / 'workspace-layout.json').is_file():
        print(f'missing workspace: {home_path}', file=sys.stderr)
        return 1
    if not dpd.require(home_path):
        return 2
    message = resources.disk_message(out_path)
    if message:
        print(message, file=sys.stderr)
        return 2
    if home_path == paths.ROOT.resolve():
        workspace.prepare_full()
    (out_path / 'tipitaka-collated').mkdir(parents=True, exist_ok=True)
    (out_path / 'informes').mkdir(parents=True, exist_ok=True)
    os.environ['FOUREDITIONS_HOME'] = str(home_path)
    os.environ['FOUREDITIONS_SALIDAS'] = str(out_path)
    os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
    os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')
    os.environ.setdefault('PYTHONDONTWRITEBYTECODE', '1')
    if str(paths.SRC) not in sys.path:
        sys.path.insert(0, str(paths.SRC))

    from foureditions.apparatus import collated

    collated_argv: list[str] = []
    if args.all:
        collated_argv.append('--all')
    if args.files:
        collated_argv.extend(['--files', args.files])
    if args.unit:
        collated_argv.extend(['--unit', args.unit])
    if args.progress:
        collated_argv.append('--progress')
    if args.force:
        collated_argv.append('--force')
    if args.no_review:
        collated_argv.append('--no-review')
    if args.no_filter:
        collated_argv.append('--no-filter')
    if args.no_mark:
        collated_argv.append('--no-mark')
    if args.with_subvariants:
        collated_argv.append('--with-subvariants')
    if args.review_all:
        collated_argv.append('--review-all')
    if args.no_cache:
        collated_argv.append('--no-cache')
    collated_argv.extend(args.volumes)
    status = int(collated.main(collated_argv) or 0)
    if status or not args.all or args.no_review or args.no_mark:
        return status
    return _new_style(out_path)


def _new_style(out_path: Path) -> int:
    """The last step of every complete regeneration: the new-style XML, cut from the one just
    written (Jorge, 2026-12-14: «siempre debe generar xml de nuevo estilo»). A run without review
    or final marking lacks the record and the cards it reads, so it makes none.

    Then the readings of Cᵉ are given their printed line, by calculation, and the readings known to be false are looked for in both XML: it warns if one is given as
    reliable again, and the files stay (Jorge, 2026-12-29)."""
    from foureditions.apparatus import calculated_lines, xml_notes_blacklist, xml_notes_new_style
    done = xml_notes_new_style.run(write=True, source=str(out_path / 'tipitaka-collated'),
                                   target=str(out_path / xml_notes_new_style.TARGET))
    print(f"new style: {done['counts'].get('files', 0)} files in {done['target']}",
          file=sys.stderr, flush=True)
    calculated_lines.write(str(out_path))
    print(xml_notes_blacklist.told(xml_notes_blacklist.run(str(out_path))), file=sys.stderr, flush=True)
    return 0


def _base_text(element: ET.Element) -> str:
    """Text of the lemma, without the apparatus readings."""
    out = [element.text or '']
    for child in element:
        if child.tag != f'{{{TEI}}}rdg':
            out.append(_base_text(child))
        out.append(child.tail or '')
    return ''.join(out)


def _do_clean() -> None:
    """Remove only what this program can make again; keep everything else."""
    import hashlib

    data, derived = paths.DATA, paths.DATA / 'derived'
    targets = [paths.BUILD / name for name in report.OWN_OUTPUTS]
    targets += [paths.BUILD / 'sn1',
                data / 'manifests' / 'provenance.json',
                data / 'manifests' / 'provenance-sn1.json']
    # each copy in data/derived goes only if its original is at hand
    if workspace.UNITS_FULL.is_file():
        targets.append(derived / 'foureditions.json')
    original, copy = data / 'support' / 'dop-errores.json', derived / 'dop-errores.json'
    if original.is_file() and copy.is_file() and original.read_bytes() == copy.read_bytes():
        targets.append(copy)
    index = derived / 'peyyala-fts.sqlite'
    if index.is_file() and (data / 'support' / 'peyyala-fts.sqlite.xz').is_file():
        with index.open('rb') as fh:
            same = hashlib.file_digest(fh, 'sha256').hexdigest() == workspace.INDEX_SHA256
        if same:
            targets.append(index)
    for path in targets:
        if path.is_dir() and not path.is_symlink():
            shutil.rmtree(path)
        elif path.exists() or path.is_symlink():
            path.unlink()
        else:
            continue
        print(f'removed {path.relative_to(paths.ROOT)}')
    print('everything else in build/ and data/ is kept')


if __name__ == '__main__':
    raise SystemExit(main())
