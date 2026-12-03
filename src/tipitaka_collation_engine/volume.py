"""Whole-volume test: collate every unit of SN I and publish its tables."""
from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import time

from . import collation, paths, trace, workspace

OUT = paths.BUILD / 'sn1'
LOCK = paths.ROOT / 'sources-sn1.lock.json'


def build(limit: int | None = None, sample: str = 'SN 1.20') -> dict:
    lock = json.loads(LOCK.read_text(encoding='utf-8'))
    workspace.prepare_table(workspace.UNITS_SN1)
    workspace.configure_engine('sn1')
    units = workspace.load_units()
    expected = int(lock.get('expected_units', len(units) - 1))
    targets = units[:expected]
    if limit:
        targets = targets[:limit]
    provenance_path = paths.DATA / 'manifests' / 'provenance-sn1.json'
    if not provenance_path.is_file():
        raise SystemExit(
            'missing data/manifests/provenance-sn1.json; '
            'run `python -m tipitaka_collation_engine sn1`')
    provenance = json.loads(provenance_path.read_text(encoding='utf-8'))

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    (OUT / '01-sources').mkdir()
    _copy_sources(OUT / '01-sources')

    metrics: list[dict] = []
    variant_rows: list[dict] = []
    started = time.time()
    for index, unit in enumerate(targets):
        t0 = time.time()
        want_trace = unit['id'] == sample
        try:
            result = collation.run_unit(units, index, trace=want_trace,
                                        raw=False, alignment=want_trace)
            rows, columns = collation.variant_rows(result)
            for row in rows:
                variant_rows.append({'unit': unit['id'], **row})
            counts = {sig: 0 for sig in columns}
            for variant in result.variants:
                for sig in columns:
                    if sig in variant.readings:
                        counts[sig] += 1
            metrics.append({
                'unit': unit['id'],
                'title': unit.get('title', ''),
                'base_words': len(result.texts['vri'].split()[:result.cutoff_display or None]),
                'window_words': len(result.texts.get('vri', '').split()),
                'variants': len(result.variants),
                **{f'n_{sig}': counts[sig] for sig in columns},
                'seconds': round(time.time() - t0, 2),
                'status': 'ok',
                'error': '',
            })
            if want_trace and result.trace is not None:
                trace_info = trace.publish(result.trace, result.report,
                                           OUT / '05-engine' / _slug(unit['id']))
            else:
                trace_info = {}
        except Exception as error:                       # noqa: BLE001 - the test reports it
            metrics.append({
                'unit': unit['id'],
                'title': unit.get('title', ''),
                'base_words': 0,
                'window_words': 0,
                'variants': 0,
                'seconds': round(time.time() - t0, 2),
                'status': 'error',
                'error': f'{type(error).__name__}: {error}',
                'trace': {},
            })
            trace_info = {}
        if (index + 1) % 25 == 0:
            elapsed = time.time() - started
            print(f'{index + 1}/{len(targets)} units, {elapsed:.1f}s', flush=True)

    summary = publish_volume(metrics, variant_rows, provenance,
                             time.time() - started, lock)
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def publish_volume(metrics: list[dict], variant_rows: list[dict], provenance: dict,
                   elapsed: float, lock: dict) -> dict:
    (OUT / '00-provenance.json').write_text(
        json.dumps(provenance, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    (OUT / '04-variants.tsv').write_text(_variants_tsv(variant_rows), encoding='utf-8')
    (OUT / 'units.tsv').write_text(_units_tsv(metrics), encoding='utf-8')
    report_text = _report(metrics, variant_rows, provenance, elapsed, lock)
    (OUT / 'REPORT.md').write_text(report_text, encoding='utf-8')
    return {
        'volume': lock['volume'],
        'units': len(metrics),
        'errors': sum(1 for m in metrics if m['status'] == 'error'),
        'variants': len(variant_rows),
        'words': sum(m['base_words'] for m in metrics),
        'seconds': round(elapsed, 1),
        'table': paths.display(OUT / '04-variants.tsv'),
        'report': paths.display(OUT / 'REPORT.md'),
    }


def _variants_tsv(rows: list[dict]) -> str:
    columns = ['Be', 'Se', 'Ke', 'Ee', 'Ce', 'Ms']
    header = ['unit', 'n', 'start', 'end', 'lemma', *columns]
    lines = ['\t'.join(header)]
    for row in rows:
        values = [row['unit'], row['n'], row['start'], row['end'], row['lemma']]
        values += [row.get(column, '') for column in columns]
        lines.append('\t'.join(str(value) for value in values))
    return '\n'.join(lines) + '\n'


def _units_tsv(metrics: list[dict]) -> str:
    columns = ['Be', 'Se', 'Ke', 'Ee', 'Ce', 'Ms']
    header = ['unit', 'title', 'base_words', 'window_words', 'variants',
              *[f'n_{sig}' for sig in columns], 'seconds', 'status', 'error']
    lines = ['\t'.join(header)]
    for m in metrics:
        values = [m['unit'], m['title'], m['base_words'], m['window_words'],
                  m['variants']]
        values += [m.get(f'n_{sig}', 0) for sig in columns]
        values += [m['seconds'], m['status'], m['error']]
        lines.append('\t'.join(str(value) for value in values))
    return '\n'.join(lines) + '\n'


def _report(metrics: list[dict], variant_rows: list[dict], provenance: dict,
            elapsed: float, lock: dict) -> str:
    errors = [m for m in metrics if m['status'] == 'error']
    slow = sorted(metrics, key=lambda m: m['seconds'], reverse=True)[:20]
    grouped = {}
    for source in provenance.get('sources', []):
        key = source['siglum']
        item = grouped.setdefault(key, {
            'name': source['name'], 'locator': [], 'commit': [], 'license': source['license'],
        })
        if source.get('locator') and source['locator'] not in item['locator']:
            item['locator'].append(source['locator'])
        commit = source.get('commit')
        if commit and commit[:12] not in item['commit']:
            item['commit'].append(commit[:12])
    source_rows = [
        [siglum, item['name'], '; '.join(item['locator']),
         ', '.join(item['commit']) or 'local', item['license']]
        for siglum, item in grouped.items()
    ]
    sample = [m for m in metrics if m['unit'] == lock.get('sample_unit')]
    lines = [
        f"# {lock['volume']} — volume test",
        '',
        f"Collation of **{len(metrics)} units** of SN I through the same engine. "
        f"Total: {sum(m['base_words'] for m in metrics):,} VRI words "
        f"({sum(m['window_words'] for m in metrics):,} in the full windows), "
        f"{len(variant_rows):,} recorded variants, {len(errors)} errors, "
        f"{elapsed:.1f} seconds.",
        '',
        'This is a test of the engine on a full volume, not a critical edition of '
        'SN I. It writes tables; for the full XML use `regenerate`.',
        '',
        '## 1. Sources',
        '',
        _table(['Siglum', 'Edition', 'Locator', 'Commit', 'Licence'], source_rows),
        '',
        '## 2. Per-unit result',
        '',
        f"Complete table: [`units.tsv`](units.tsv). The first 30 units:",
        '',
        _table(['Unit', 'Words', 'Variants', 'Seconds', 'Status'],
               [[m['unit'], m['base_words'], m['variants'],
                 m['seconds'], m['status']] for m in metrics[:30]]),
        '',
        f"Slowest 20 units (the sample unit includes trace and direct-alignment overhead):",
        '',
        _table(['Unit', 'Words', 'Variants', 'Seconds'],
               [[m['unit'], m['base_words'], m['variants'], m['seconds']] for m in slow]),
        '',
        '## 3. Errors',
        '',
    ]
    if errors:
        lines.append(_table(['Unit', 'Error'],
                            [[m['unit'], m['error']] for m in errors]))
    else:
        lines.append('No unit failed.')
    lines += [
        '',
        '## 4. Trace sample',
        '',
    ]
    if sample:
        lines.append(f"The trace of {sample[0]['unit']} is in "
                     f"`05-engine/{_slug(sample[0]['unit'])}/`.")
    else:
        lines.append('No sample unit selected.')
    lines += [
        '',
        '## 5. Method and limits',
        '',
        '- Same engine, same six witnesses and same rules as the single-unit build.',
        '- The source files are the complete volume files; no per-unit excerpts.',
        '- The counted base text stops before the next unit title when the title is '
        'present in the VRI window.',
        '- The volume test does not apply the full project editorial layers or the '
        'web application; it is a collation stress test.',
        '- The raw `_collate` count may exceed the published apparatus count: the '
        'engine composition and title cutoff remove entries.',
        '',
        '## 6. Reproduce',
        '',
        '```bash',
        'python -m tipitaka_collation_engine sn1',
        '```',
        '',
    ]
    return '\n'.join(lines)


def _copy_sources(target: Path) -> None:
    mapping = {
        'B-vri.xml': paths.DATA / 'raw' / 'vri-xml' / 's0301m.mul.xml',
        'S-se.txt': paths.DATA / 'raw' / 'Canonical' / '15-Samyutta-1.txt',
        'K-ke-29.txt': paths.DATA / 'raw' / 'khmer' / 'Canonical' / '29-sn1.txt',
        'K-ke-30.txt': paths.DATA / 'raw' / 'khmer' / 'Canonical' / '30-sn2.txt',
        'E-pts.htm': paths.DATA / 'raw' / 'gretil' / 'Pali Text Society Edition (Ee)' / '2_sut' / '3_samyu' / 'samyu1ou.htm',
        'C-bjt-1.json': paths.DATA / 'raw' / 'bjt-roman' / 'sn-1.json',
        'C-bjt-3.json': paths.DATA / 'raw' / 'bjt-roman' / 'sn-1-3.json',
        'C-bjt-7.json': paths.DATA / 'raw' / 'bjt-roman' / 'sn-1-7.json',
        'M-ms.manifest': paths.DATA / 'manifests' / 'ms-sn1.sha256',
    }
    for name, source in mapping.items():
        if source.is_file():
            shutil.copy2(source, target / name)
    (target / 'README.txt').write_text(
        'Volume source files: VRI s0301m, Thai 15, Khmer 29, GRETIL samyu1ou, '
        'BJT sn-1 (romanised), Mahāsaṅgīti manifest.\n', encoding='utf-8')


def _slug(unit: str) -> str:
    return unit.replace(' ', '-').replace('.', '-')


def _table(headers: list[str], rows: list[list]) -> str:
    def clean(value) -> str:
        return str(value).replace('|', '\\|').replace('\n', ' ')
    lines = ['| ' + ' | '.join(clean(h) for h in headers) + ' |',
             '|' + '|'.join('---' for _ in headers) + '|']
    for row in rows:
        lines.append('| ' + ' | '.join(clean(c) for c in row) + ' |')
    return '\n'.join(lines)
