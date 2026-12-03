"""Publish the intermediate steps and the human-readable build report."""
from __future__ import annotations

from dataclasses import asdict
import json
from pathlib import Path
import shutil

from . import collation, paths, trace as trace_module

SIGLA_ORDER = ('Be', 'Se', 'Ke', 'Ee', 'Ce', 'Ms')
FILE_NAMES = {
    'vri': 'B-vri', 'se': 'S-se', 'ke': 'K-ke',
    'pts': 'E-pts', 'bjt': 'C-bjt', 'ms': 'M-ms',
}


# Everything the single-unit build writes under build/. Nothing else is removed.
OWN_OUTPUTS = (
    '00-provenance.json', '01-sources', '02-normalized', '03-alignment.tsv',
    '04-variants.json', '04-variants.tsv', '05-engine', 'REPORT.md', 'sn56.11.xml',
)


def reset() -> None:
    """Remove the previous single-unit build; keep everything else in build/."""
    build = paths.BUILD
    for name in OWN_OUTPUTS:
        child = build / name
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink(missing_ok=True)
    build.mkdir(parents=True, exist_ok=True)


def publish(result: collation.Result, provenance: dict, tei_info: dict) -> dict:
    build = paths.BUILD
    build.mkdir(parents=True, exist_ok=True)
    (build / '01-sources').mkdir(exist_ok=True)
    (build / '02-normalized').mkdir(exist_ok=True)

    (build / '00-provenance.json').write_text(
        json.dumps(provenance, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')

    for edition, text in result.raw_documents.items():
        _write(build / '01-sources' / f'{FILE_NAMES.get(edition, edition)}.txt', text)
    for edition, text in result.texts.items():
        _write(build / '02-normalized' / f'{FILE_NAMES.get(edition, edition)}.txt', text)

    alignment = _alignment_tsv(result)
    _write(build / '03-alignment.tsv', alignment)
    rows, columns = collation.variant_rows(result)
    _write(build / '04-variants.tsv', _variants_tsv(rows, columns))
    _write(build / '04-variants.json', json.dumps(
        [asdict(v) for v in result.variants], ensure_ascii=False, indent=1,
        sort_keys=True) + '\n')

    stats = collation.stats(result)
    trace_info = trace_module.publish(result.trace, result.report) if result.trace else {}
    report = _report(result, provenance, stats, tei_info, columns, trace_info)
    _write(build / 'REPORT.md', report)
    return {
        'build': paths.display(build),
        'stats': stats,
        'tei': tei_info,
        'trace': trace_info,
        'variants_tsv': paths.display(build / '04-variants.tsv'),
        'report': paths.display(build / 'REPORT.md'),
    }


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if text.endswith('\n') else text + '\n', encoding='utf-8')


def _alignment_tsv(result: collation.Result) -> str:
    if not result.alignment:
        return ('column\t' + '\t'.join(SIGLA_ORDER) + '\n'
                '# no direct alignment: ' + (result.alignment_error or 'unknown error') + '\n')
    witnesses = result.alignment['witnesses']
    lines = ['column\t' + '\t'.join(witnesses)]
    for number, row in enumerate(result.alignment['rows'], 1):
        cells = [str(cell) if cell not in (None, '') else '∅' for cell in row]
        lines.append(str(number) + '\t' + '\t'.join(cells))
    return '\n'.join(lines) + '\n'


def _variants_tsv(rows: list[dict], columns: list[str]) -> str:
    header = ['n', 'start', 'end', 'lemma', *columns]
    lines = ['\t'.join(header)]
    for row in rows:
        values = [row['n'], row['start'], row['end'], row['lemma']]
        values += [row.get(column, '') for column in columns]
        lines.append('\t'.join(str(value) for value in values))
    return '\n'.join(lines) + '\n'


def _report(result: collation.Result, provenance: dict, stats: dict,
            tei_info: dict, columns: list[str], trace_info: dict) -> str:
    unit = result.unit
    order = {'vri': 0, 'se': 1, 'ke': 2, 'pts': 3, 'bjt': 4, 'ms': 5}
    sources = sorted(provenance.get('sources', []),
                     key=lambda s: order.get(s.get('edition'), 99))
    source_rows = [
        [s['siglum'], s['name'], s.get('locator', ''),
         s.get('commit', '')[:12] if s.get('commit')
         else ('ZIP' if s.get('edition') == 'pts' else 'local'),
         s['license']]
        for s in sources
    ]
    witness_rows = [
        [sig, data['words'], data['variants'], data['readings'], data['omissions']]
        for sig, data in stats['by_witness'].items()
    ]
    diagnostics = collation.report_digest(result.report)
    sample = _sample_rows(result, columns, limit=25)
    raw_counts = {FILE_NAMES.get(k, k): len(v.split()) for k, v in result.raw_documents.items()}
    norm_counts = {FILE_NAMES.get(k, k): len(v.split()) for k, v in result.texts.items()}
    corrections = _json_count(paths.ROOT / 'editorial' / 'pts' / 'correcciones-gretil.json',
                              'correcciones')
    exceptions = _json_count(paths.ROOT / 'editorial' / 'cotejo' / 'excepciones-a.json')

    lines = []
    lines.append(f"# {unit['id']} — collated edition")
    lines.append('')
    lines.append(f"**{unit.get('title', '')}**. Collation of six editions over the "
                 f"normalised VRI text. Reproducible build from `sources.lock.json`.")
    lines.append('')
    lines.append('## 1. What was done')
    lines.append('')
    lines.append('1. The sources pinned by URL, commit and SHA-256 were downloaded '
                 '(`fetch`).')
    lines.append('2. The passage was extracted from each edition through its locator '
                 '(VRI paragraph, Thai/Khmer lines, PTS/BJT pages, Mᵉ segments).')
    lines.append('3. The six transcriptions were normalised to a common notation '
                 '(`02-normalized`).')
    lines.append('4. The words were aligned with CollateX (`03-alignment.tsv`).')
    lines.append('5. The engine window, abbreviation and mark rules were applied, and '
                 'the apparatus was produced (`04-variants.tsv`).')
    lines.append(f"6. The TEI XML was written with {tei_info['apps']} apparatus entries, "
                 f"together with this report.")
    lines.append('')
    lines.append('The base text is **Bᵉ (VRI)**; the other five editions are witnesses. '
                 '«=» means that the witness has no difference recorded at that word, '
                 'not necessarily that it reads exactly the same: the apparatus only '
                 'writes what the engine can support from that edition window.')
    lines.append('')
    lines.append('## 2. Sources')
    lines.append('')
    lines.append(_table(['Siglum', 'Edition', 'Locator', 'Commit', 'Licence'], source_rows))
    lines.append('')
    lines.append('URLs, byte counts and hashes are in '
                 '[`00-provenance.json`](00-provenance.json) and `sources.lock.json`.')
    lines.append('')
    lines.append('## 3. Step 1: extraction')
    lines.append('')
    lines.append('Each edition was read through the locator in the unit table. '
                 'Page-cited editions (Eᵉ, Cᵉ) bring text from neighbouring pages; '
                 'step 5 trims that window. Word counts before normalisation:')
    lines.append('')
    lines.append(_table(['File', 'Words'], [[k, v] for k, v in raw_counts.items()]))
    lines.append('')
    lines.append('The starting texts are in `01-sources/`. For page-cited editions, '
                 '`01-sources` shows the initial extraction from the unit pages; '
                 '`02-normalized` shows the full window passed to the collation, '
                 'which extends to the next unit and is later trimmed by the engine.')
    lines.append('')
    lines.append('## 4. Step 2: normalisation')
    lines.append('')
    lines.append('Normalisation unifies, among other things:')
    lines.append('')
    lines.append('- case;')
    lines.append('- nasal notation (`ṃ`/`ṁ`), retroflex consonants and long vowels;')
    lines.append('- punctuation and typographic marks;')
    lines.append('- word division and joining by elision sandhi;')
    lines.append('- abbreviations `pe…` and equivalent marks.')
    lines.append('')
    lines.append('The six normalised sequences, exactly those entering the aligner, '
                 'are in `02-normalized/`:')
    lines.append('')
    lines.append(_table(['File', 'Words'], [[k, v] for k, v in norm_counts.items()]))
    lines.append('')
    lines.append('`qnullq` in the E-pts file is the engine sentinel for a word '
                 'truncated in the PTS source; it is not Pāli text. It is shown as '
                 '`…` in the alignment table.')
    lines.append('')
    lines.append('## 5. Step 3: alignment')
    lines.append('')
    if result.alignment:
        lines.append(f"CollateX aligned {len(result.alignment['rows'])} alignment columns. "
                     "Each row of `03-alignment.tsv` is a column; `∅` is a gap. "
                     "A cell may contain a run of words, not necessarily one word. "
                     "This table is the direct alignment of the normalised texts, "
                     "before the window and abbreviation rules. Page windows may leave "
                     "front matter at the start (visible in Ee: the uddāna of the "
                     "preceding vagga); the engine records it as an addition and it "
                     "does not become a variant of the base.")
    else:
        lines.append('The direct alignment could not be produced: '
                     f'`{result.alignment_error}`. The final apparatus was still computed.')
    lines.append('')
    lines.append('## 6. Step 4: apparatus')
    lines.append('')
    lines.append(f"**{stats['variants']} variants** were recorded over "
                 f"{stats['base_words']} VRI words "
                 f"({stats['base_words_collated']} words in collated form).")
    lines.append('')
    lines.append(_table(['Siglum', 'Window words', 'Variants', 'Readings', 'Omissions'],
                        witness_rows))
    lines.append('')
    window_words = len(result.texts.get('vri', '').split())
    lines.append(f'The normalized window has {window_words} VRI words; the XML base '
                 f"text has {stats['base_words']} because it stops before the title "
                 'of the next unit.')
    lines.append('')
    lines.append(f'Approved PTS corrections inside the window: {corrections}. '
                 f'Collation exceptions declared for this unit: {exceptions}.')
    lines.append('')
    if result.dropped:
        lines.append('One variant that fell on the title of the next unit, dragged in '
                     'by the VRI window, was excluded from the apparatus: '
                     + '; '.join(f"end {d['position']}, «{d['lemma']}»" for d in result.dropped)
                     + '. The title is not part of SN 56.11.')
        lines.append('')
    if diagnostics:
        lines.append('Engine diagnostics:')
        lines.append('')
        lines.append(_table(['Indicator', 'Value'], diagnostics))
        lines.append('')
    lines.append('First variants (the complete table is '
                 '[`04-variants.tsv`](04-variants.tsv)):')
    lines.append('')
    lines.append(_table(['n', 'Start', 'End', 'Lemma', *columns], sample))
    lines.append('')
    lines.append('## 7. Step 5: XML')
    lines.append('')
    lines.append('The TEI XML is in [`sn56.11.xml`](sn56.11.xml). Each `<app>` carries '
                 'the word number (`@n`), the lemma (`<lem>`) and one `<rdg>` per '
                 'witness with a difference. Omissions are written as '
                 '`<gap reason="omitted"/>`.')
    lines.append('')
    if tei_info.get('display_map_failures'):
        lines.append('Warning: some variants could not be anchored in the punctuated '
                     'text, so the XML uses the collated form. The cases are in '
                     '`tei_info` and in the build log.')
        lines.append('')
    lines.append('## 8. Engine trace')
    lines.append('')
    if trace_info:
        lines.append('The intermediate stages captured without modifying the engine '
                     'are in `05-engine/`:')
        lines.append('')
        lines.append(f"- `00-gate.tsv`: witness overlap scores "
                     f"({trace_info.get('gate', 0)} rows).")
        lines.append(f"- `01-collation-form/`: edition texts after `_for_collation` "
                     f"({trace_info.get('collation_forms', 0)} forms; "
                     f"{trace_info.get('auxiliary_calls', 0)} auxiliary calls summarised "
                     f"in `auxiliary.tsv`).")
        lines.append(f"- `02-windows.tsv`: window before and after `trim_window` "
                     f"({trace_info.get('windows', 0)} calls).")
        lines.append(f"- `03-blocks.tsv`: blocks produced by `blocks()` "
                     f"({trace_info.get('blocks', 0)} blocks).")
        lines.append(f"- `04-collate-calls.tsv`: calls to `_collate` "
                     f"({trace_info.get('collate_calls', 0)} calls).")
        lines.append(f"- `05-prepared/`: texts actually passed to `_collate`.")
        lines.append(f"- `06-alignment/`: tables returned by CollateX for those calls "
                     f"({trace_info.get('tables', 0)} tables; cells may contain runs).")
        lines.append(f"- `07-diagnostics.json`: the engine's full diagnostics.")
        lines.append(f"- `08-decisions.jsonl`: one record per rule application that "
                     f"changed a row or a reading "
                     f"({trace_info.get('decisions', 0)} records). Each row-level "
                     f"record carries the base-word range, the witness, and the cell "
                     f"before and after; variant-level records carry the position.")
        lines.append('')
        if trace_info.get('main_raw_variants'):
            lines.append(f"The main `_collate` call returned "
                         f"{trace_info['main_raw_variants']} raw entries; the final "
                         f"apparatus has {len(result.variants)} after the engine "
                         f"composition and the title cutoff. The trace states the raw "
                         f"count, the report states the published count.")
            lines.append('')
        lines.append('The trace is produced by wrapping the engine functions during '
                     'the run; it does not change their behaviour. The decision log '
                     'covers the row rules and post-collation filters that move or '
                     'remove text; predicates internal to the row loop (sandhi, '
                     'abbreviation, window surplus, mark inspection) are counted in '
                     '`07-diagnostics.json`, not logged per call.')
    else:
        lines.append('No trace was captured.')
    lines.append('')
    lines.append('## 9. What is excluded')
    lines.append('')
    lines.append('- The full project web application and review tools.')
    lines.append('- Editorial correction layers, reviewer decisions and AI judgements.')
    lines.append('- DPD queries and the external resources the full project '
                 'uses for compounds and abbreviations.')
    lines.append('- Reproduction of the complete critical XML: this illustrates '
                 'collation, it does not publish the critical edition.')
    lines.append('')
    lines.append('## 10. Reproduce')
    lines.append('')
    lines.append('```bash')
    lines.append('python3 -m venv .venv')
    lines.append('. .venv/bin/activate')
    lines.append('python -m pip install -e .')
    lines.append('python -m tipitaka_collation_engine all')
    lines.append('```')
    lines.append('')
    lines.append('`python -m tipitaka_collation_engine fetch` only downloads and verifies; '
                 '`python -m tipitaka_collation_engine build` uses what was downloaded; '
                 '`python -m tipitaka_collation_engine all` '
                 'does both. The Cambodian text is copied from `data/local/khmer/` '
                 'because it has no public download repository: it comes from a '
                 'Taipei group and is distributed free of charge.')
    lines.append('')
    return '\n'.join(lines)


def _json_count(path: Path, key: str | None = None) -> int:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return 0
    if key is not None:
        data = data.get(key, [])
    return len(data) if isinstance(data, list) else 0


def _sample_rows(result: collation.Result, columns: list[str], limit: int) -> list[list]:
    rows, _ = collation.variant_rows(result)
    out = []
    for row in rows[:limit]:
        out.append([row['n'], row['start'], row['end'], row['lemma'],
                    *[row.get(column, '') for column in columns]])
    return out


def _table(headers: list[str], rows: list[list]) -> str:
    def clean(value) -> str:
        text = str(value).replace('|', '\\|').replace('\n', ' ')
        return text
    lines = ['| ' + ' | '.join(clean(h) for h in headers) + ' |',
             '|' + '|'.join('---' for _ in headers) + '|']
    for row in rows:
        lines.append('| ' + ' | '.join(clean(c) for c in row) + ' |')
    return '\n'.join(lines)
