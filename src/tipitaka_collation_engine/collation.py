"""Run the real collation of the copied engine and expose its results."""
from __future__ import annotations

from dataclasses import dataclass, field
import json
from typing import Any

from . import paths, workspace

#: Order of the editions in the apparatus. The base text is the VRI (Bᵉ).
EDITIONS = ('vri', 'se', 'ke', 'pts', 'bjt', 'ms')


@dataclass
class Result:
    unit: dict
    units: list[dict]
    texts: dict[str, str]
    variants: list[Any]
    report: dict
    sheets: dict
    alignment: dict = field(default_factory=dict)
    alignment_error: str = ''
    raw_documents: dict[str, str] = field(default_factory=dict)
    cutoff_collated: int = 0
    cutoff_display: int = 0
    dropped: list[dict] = field(default_factory=list)
    trace: Any = None


def run() -> Result:
    workspace.prepare_table()
    workspace.configure_engine('sn56')
    units = workspace.load_units()
    return run_unit(units, 0, trace=True, raw=True, alignment=True)


def run_unit(units: list[dict], index: int, trace: bool = False,
             raw: bool = False, alignment: bool = True) -> Result:
    paths.configure()

    from foureditions.alignment import collate

    unit = units[index]
    report: dict = {}
    sheets: dict = {}
    texts = collate.texts(units, index, report, sheets)
    tracer = None
    if trace:
        from .trace import Tracer

        tracer = Tracer(collate, texts)
        tracer.install()
    try:
        variants = collate.variantes(texts, report, sheets)
    finally:
        if tracer is not None:
            tracer.uninstall()
    cutoff_collated, cutoff_display = _unit_cutoff(collate, unit, units[index:index + 2], texts)
    kept, dropped = [], []
    for variant in variants:
        if variant.position <= cutoff_collated:
            kept.append(variant)
        else:
            dropped.append({
                'position': variant.position,
                'lemma': variant.base,
                'reason': 'falls on the title of the next unit, dragged in by the VRI window',
            })
    if alignment:
        alignment_info, error = _direct_alignment(collate, texts)
    else:
        alignment_info, error = {}, ''
    raw_documents = _raw_documents(unit, units) if raw else {}
    return Result(unit, units, texts, kept, report, sheets,
                  alignment_info, error, raw_documents,
                  cutoff_collated, cutoff_display, dropped, tracer)


def _unit_cutoff(collate, unit: dict, units: list[dict],
                 texts: dict[str, str]) -> tuple[int, int]:
    """Where the unit ends and the title of the next one begins.

    The VRI numbers by paragraphs, and the title of SN 56.12 falls at the end
    of SN 56.11's paragraph. It is excluded from the text and the apparatus: it
    is not a variant of this sutta.
    """
    collated = collate._for_collation(texts['vri']).split()
    if len(units) < 2:
        return len(collated), len(texts['vri'].split())
    title = (units[1].get('title') or '').strip()
    if not title:
        return len(collated), len(texts['vri'].split())
    title_tokens = collate._for_collation(title).lower().split()
    if not title_tokens:
        return len(collated), len(texts['vri'].split())
    cutoff_collated = len(collated)
    for index in range(len(collated) - len(title_tokens), -1, -1):
        if collated[index:index + len(title_tokens)] == title_tokens:
            cutoff_collated = index
            break
    display = texts['vri'].split()
    cutoff_display = len(display)
    for index in range(len(display) - len(title_tokens), -1, -1):
        if [t.lower().strip('.,;:!?()[]‘’“”\'"') for t in display[index:index + len(title_tokens)]] == title_tokens:
            cutoff_display = index
            break
    # The next unit's number («2.») is not text of this unit either.
    while cutoff_display > 0 and not display[cutoff_display - 1].strip('.,;:!?()[]‘’“”\'"'):
        cutoff_display -= 1
    while cutoff_display > 0 and display[cutoff_display - 1].strip('.').isdigit():
        cutoff_display -= 1
    return cutoff_collated, cutoff_display


def _direct_alignment(collate, texts: dict[str, str]) -> tuple[dict, str]:
    """Direct CollateX alignment of the normalised texts.

    This is the column table the aligner sees before the window, abbreviation
    and mark rules applied by `variantes`. It is published as reading material,
    not as the final apparatus.
    """
    try:
        from collatex import Collation, collate as run_collate

        columns = [e for e in EDITIONS if e in texts]
        collation = Collation()
        for edition in columns:
            collation.add_witness({
                'id': collate.SIGLUM[edition],
                'tokens': collate._tokens(texts[edition]),
            })
        table = run_collate(collation, output='json')
        if isinstance(table, str):
            table = json.loads(table)
        rows = list(zip(*table['table'])) if table.get('table') else []
        return {
            'witnesses': table.get('witnesses', []),
            'rows': [[_plain_cell(cell) for cell in row] for row in rows],
        }, ''
    except Exception as error:                       # noqa: BLE001 - reported, not hidden
        return {}, f'{type(error).__name__}: {error}'


def _plain_cell(value) -> str:
    """Flatten a CollateX cell (token, token list or None) into plain text."""
    if value is None:
        return ''
    if isinstance(value, str):
        return ' '.join(value.split())
    if isinstance(value, list):
        parts = []
        for item in value:
            if isinstance(item, dict):
                parts.append(str(item.get('t') or item.get('n') or ''))
            else:
                parts.append(str(item))
        return ' '.join(''.join(parts).split()).replace('qnullq', '…')
    if isinstance(value, dict):
        return str(value.get('t') or value.get('n') or '').strip().replace('qnullq', '…')
    return str(value).strip().replace('qnullq', '…')


def _raw_documents(unit: dict, units: list[dict]) -> dict[str, str]:
    """The starting texts, before normalisation, for step 01."""
    from foureditions.alignment import pali_norm

    document = pali_norm.document(unit)
    out = dict(document.raw or {})
    try:
        from foureditions.sources import ms

        ids, _ = ms.link(unit, units)
        pieces = [text for ident in ids for _, text in ms.segments(ident, raw=True, con_rotulos=True)]
        if pieces:
            out['ms'] = ' '.join(pieces)
    except Exception:                                # noqa: BLE001 - Mᵉ is optional
        pass
    return out


def variant_rows(result: Result) -> tuple[list[dict], list[str]]:
    from foureditions.alignment import collate

    columns = [collate.SIGLUM[e] for e in EDITIONS if e in result.texts]
    rows = []
    for number, variant in enumerate(result.variants, 1):
        row: dict[str, Any] = {
            'n': number,
            'start': variant.position - len(variant.base.split()) + 1,
            'end': variant.position,
            'lemma': variant.base,
        }
        for edition in EDITIONS:
            if edition not in result.texts:
                continue
            siglum = collate.SIGLUM[edition]
            if siglum not in variant.readings:
                row[siglum] = '='
                continue
            reading = variant.readings[siglum]
            row[siglum] = 'om.' if reading == '' else reading
        rows.append(row)
    return rows, columns


def stats(result: Result) -> dict:
    from foureditions.alignment import collate

    by_witness = {}
    for edition in EDITIONS:
        if edition not in result.texts:
            continue
        siglum = collate.SIGLUM[edition]
        readings = omissions = appearances = 0
        for variant in result.variants:
            if siglum in variant.readings:
                appearances += 1
                if variant.readings[siglum] == '':
                    omissions += 1
                else:
                    readings += 1
        by_witness[siglum] = {
            'edition': edition,
            'words': len(result.texts[edition].split()),
            'variants': appearances,
            'readings': readings,
            'omissions': omissions,
        }
    return {
        'variants': len(result.variants),
        'base_words': len(result.texts.get('vri', '').split()[:result.cutoff_display or None]),
        'base_words_collated': len(_collation_base(result).split()[:result.cutoff_collated or None]),
        'by_witness': by_witness,
    }


def _collation_base(result: Result) -> str:
    from foureditions.alignment import collate

    return collate._for_collation(result.texts['vri'])


def collation_base(result: Result) -> str:
    return _collation_base(result)


def report_digest(report: dict) -> list[tuple[str, str]]:
    """Select the engine diagnostics that can be read without code."""
    labels = {
        'peyyāla': 'abbreviation marks (peyyāla) counted',
        'divisiones unidas': 'word divisions joined by sandhi',
        'junturas de sandhi': 'sandhi junctions recorded',
        'palabras de ventana recortadas': 'extra words trimmed from the window',
        'tramos por expansión': 'abbreviation spans located by expansion',
        'marcas en el texto cotejado': 'abbreviation marks inside the collated text',
        'bloques cotejados': 'independent alignment blocks',
        'abrevia sin alcance conocido': 'abbreviations whose extent could not be fixed',
        'palabras de sobra por delante': 'window words before the unit',
        'testigos descartados': 'witnesses discarded for lack of overlap',
        'pts: página de inicio tomada de la VRI': 'PTS start page corrected from the VRI',
        'pts: ventana con páginas sin revisar, sin testigo': 'PTS pages without review',
    }
    out = []
    for key, label in labels.items():
        if key not in report:
            continue
        value = report[key]
        if isinstance(value, (dict, list)):
            value = json.dumps(value, ensure_ascii=False, sort_keys=True)
        out.append((label, str(value)))
    return out
