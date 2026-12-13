"""Write the collated edition as TEI.

The base text is the normalised VRI, the same text that was aligned. Each
variant is inserted as `<app>` where its lemma stands; readings keep the
edition siglum and a reading that is not there uses `<gap reason="absent"/>`.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

from . import collation, paths

TEI = 'http://www.tei-c.org/ns/1.0'
ET.register_namespace('', TEI)

WITNESS_ORDER = ('vri', 'se', 'ke', 'pts', 'bjt', 'ms')
SIGLA = {'vri': 'Be', 'se': 'Se', 'ke': 'Ke', 'pts': 'Ee', 'bjt': 'Ce', 'ms': 'Ms'}
NAMES = {
    'vri': 'VRI / Chaṭṭha Saṅgāyana (Bᵉ)',
    'se': 'Syāmaraṭṭha / Thai Royal (Sᵉ)',
    'ke': 'Cambodian (Kᵉ)',
    'pts': 'Pali Text Society / GRETIL (Eᵉ)',
    'bjt': 'Buddha Jayanti (Cᵉ)',
    'ms': 'Mahāsaṅgīti / SuttaCentral (Mᵉ)',
}


def q(tag: str) -> str:
    return f'{{{TEI}}}{tag}'


def write(result: collation.Result, provenance: dict, dest: Path) -> dict:
    root = ET.Element(q('TEI'))
    header = ET.SubElement(root, q('teiHeader'))
    text = ET.SubElement(root, q('text'))
    body = ET.SubElement(text, q('body'))
    info = _unit_content(body, result)
    _header(header, result, provenance, info['used_collation_text'],
            title_text=f"{result.unit.get('title', '')} — collated edition",
            variants=len(result.variants), words=info['base_words'], units=1)
    _finish(root, dest)
    return {'path': paths.display(dest), **info}


def _unit_content(parent: ET.Element, result: collation.Result) -> dict:
    display = result.texts['vri'].split()[:result.cutoff_display or None]
    collated = collation.collation_base(result).split()[:result.cutoff_collated or None]
    mapping = _display_map(display, collated)
    variants = list(result.variants)
    use_collation = False
    for variant in variants:
        start = variant.position - len(variant.base.split())
        end = variant.position - 1
        if start not in mapping or end not in mapping:
            use_collation = True
            break

    tokens = collated if use_collation else display
    starts: dict[int, tuple] = {}
    for variant in variants:
        start = variant.position - len(variant.base.split())
        end = variant.position - 1
        # `starts` and `end` must count the same tokens as the loop below; `n`
        # keeps the collation position, as in 04-variants.tsv.
        if use_collation:
            first, last = start, end
            lemma = variant.base
        else:
            display_start, display_end = mapping[start], mapping[end]
            first, last = display_start, display_end
            lemma = ' '.join(display[display_start:display_end + 1])
        starts[first] = (variant, last, lemma, start)

    div = ET.SubElement(parent, q('div'), {'type': 'sutta', 'n': result.unit['id']})
    head = ET.SubElement(div, q('head'))
    head.text = result.unit.get('title') or result.unit['id']
    paragraph = ET.SubElement(div, q('p'), {'type': 'collation-base'})

    current = None
    index = 0
    while index < len(tokens):
        if index in starts:
            variant, end, lemma, start = starts[index]
            if paragraph.text is not None:
                if current is None:
                    paragraph.text = paragraph.text.rstrip() + ' '
                else:
                    current.tail = (current.tail or '').rstrip() + ' '
            app = ET.SubElement(paragraph, q('app'), {
                'n': str(start + 1),
                'type': 'collation',
            })
            lem = ET.SubElement(app, q('lem'))
            lem.text = lemma
            for edition in WITNESS_ORDER:
                if edition not in result.texts:
                    continue
                siglum = _siglum_for(edition)
                if siglum not in variant.readings:
                    continue
                reading = variant.readings[siglum]
                rdg = ET.SubElement(app, q('rdg'), {'wit': f'#{siglum}'})
                if reading == '':
                    ET.SubElement(rdg, q('gap'), {'reason': 'absent'})
                else:
                    rdg.text = reading
            current = app
            index = end + 1
            continue
        token = tokens[index]
        if current is not None:
            current.tail = (current.tail or '').rstrip() + ' ' + token
        elif paragraph.text is None:
            paragraph.text = token
        else:
            paragraph.text = (paragraph.text or '').rstrip() + ' ' + token
        index += 1
    return {
        'apps': len(starts),
        'base_words': len(tokens),
        'used_collation_text': use_collation,
        'display_map_failures': _mapping_failures(display, collated, mapping, variants),
    }


def _finish(root: ET.Element, dest: Path) -> None:
    tree = ET.ElementTree(root)
    _clean_whitespace(root)
    _pretty(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tree.write(dest, encoding='utf-8', xml_declaration=True)
    with dest.open('ab') as fh:
        fh.write(b'\n')


def _clean_whitespace(element: ET.Element) -> None:
    """Collapse indentation inside mixed content and empty the gaps."""
    if element.text is not None:
        text = re.sub(r'\s+', ' ', element.text)
        element.text = text if text.strip() else None
    if element.tail is not None:
        tail = re.sub(r'\s+', ' ', element.tail)
        element.tail = tail if tail.strip() else ' '
    if element.tag == q('app'):
        for child in element:
            _clean_whitespace(child)
            child.tail = None
        return
    for child in element:
        _clean_whitespace(child)


def _pretty(element: ET.Element, level: int = 0) -> None:
    """Indent block structure while keeping the mixed-content paragraph compact."""
    if element.tag == q('p'):
        return
    if len(element):
        if element.text is None or not element.text.strip():
            element.text = '\n' + '  ' * (level + 1)
        for child in element:
            _pretty(child, level + 1)
            child.tail = '\n' + '  ' * (level + 1)
        element[-1].tail = '\n' + '  ' * level


def _siglum_for(edition: str) -> str:
    # collate.SIGLUM is the authority; kept here only as a defensive fallback.
    try:
        from foureditions.alignment import collate as engine

        return engine.SIGLUM[edition]
    except Exception:                                # noqa: BLE001
        return SIGLA[edition]


def _core(token: str) -> str:
    token = token.lower()
    if '…' in token:
        token = token.split('…', 1)[0]
    return re.sub(r'[^\wāīūṛṝḷḹṃṁñṅṇṭḍśṣ]+', '', token)


def _display_map(display: list[str], collated: list[str]) -> dict[int, int]:
    """Map a collated-word index (0-based) to the visible-text index."""
    mapping: dict[int, int] = {}
    ci = 0
    for di, token in enumerate(display):
        core = _core(token)
        if not core:
            continue
        if ci < len(collated) and core == collated[ci]:
            mapping[ci] = di
            ci += 1
    return mapping


def _mapping_failures(display: list[str], collated: list[str],
                      mapping: dict[int, int], variants: list) -> list[dict]:
    failures = []
    for variant in variants:
        start = variant.position - len(variant.base.split())
        end = variant.position - 1
        if start not in mapping or end not in mapping:
            failures.append({
                'position': variant.position,
                'lemma': variant.base,
                'display_tokens': len(display),
                'collated_tokens': len(collated),
            })
    return failures


def _header(header: ET.Element, result: collation.Result,
            provenance: dict, used_collation: bool,
            title_text: str | None = None, variants: int | None = None,
            words: int | None = None, units: int | None = None) -> None:
    file_desc = ET.SubElement(header, q('fileDesc'))
    title_stmt = ET.SubElement(file_desc, q('titleStmt'))
    title = ET.SubElement(title_stmt, q('title'))
    title.text = title_text or f"{result.unit.get('title', '')} — collated edition"
    resp = ET.SubElement(title_stmt, q('respStmt'))
    ET.SubElement(resp, q('resp')).text = 'Collation, normalisation and apparatus'
    ET.SubElement(resp, q('name')).text = 'tipitaka-collation-engine'

    publication = ET.SubElement(file_desc, q('publicationStmt'))
    ET.SubElement(publication, q('p')).text = (
        ('Volume collation generated from the six editions listed below. '
         'It is not a published critical edition.')
        if units and units > 1 else
        ('Collated edition generated from the six editions listed below. '
         'It is not a published critical edition.')
    )

    source_desc = ET.SubElement(file_desc, q('sourceDesc'))
    ET.SubElement(source_desc, q('p')).text = (
        'Starting texts are pinned by URL, commit and SHA-256 in sources.lock.json.'
    )
    list_wit = ET.SubElement(source_desc, q('listWit'))
    by_id = {item['id']: item for item in provenance.get('sources', [])}
    for edition in WITNESS_ORDER:
        if edition not in result.texts:
            continue
        siglum = _siglum_for(edition)
        witness = ET.SubElement(list_wit, q('witness'), {
            'xml:id': siglum,
            'corresp': f'#src-{edition}',
        })
        witness.text = NAMES[edition]

    for edition in WITNESS_ORDER:
        if edition not in result.texts:
            continue
        item = by_id.get(edition, {})
        bibl = ET.SubElement(source_desc, q('bibl'), {'xml:id': f'src-{edition}'})
        ET.SubElement(bibl, q('title')).text = item.get('name', NAMES[edition])
        if item.get('locator'):
            ET.SubElement(bibl, q('idno'), {'type': 'locator'}).text = item['locator']
        if item.get('commit'):
            ET.SubElement(bibl, q('idno'), {'type': 'commit'}).text = item['commit']
        if item.get('url'):
            ET.SubElement(bibl, q('ref'), {'target': item['url']}).text = item['url']
        ET.SubElement(bibl, q('note'), {'type': 'license'}).text = item.get('license', '')

    encoding = ET.SubElement(header, q('encodingDesc'))
    project = ET.SubElement(encoding, q('projectDesc'))
    ET.SubElement(project, q('p')).text = (
        'The collation uses the Four Editions engine copied in src/. The base '
        'text is the VRI; the other five editions are witnesses. Normalisation '
        'unifies notation, case, punctuation and elision sandhi before '
        'alignment. The apparatus records only the differences the engine can '
        'support from each edition window.'
    )
    editorial = ET.SubElement(encoding, q('editorialDecl'))
    ET.SubElement(editorial, q('p')).text = (
        'The full project editorial layers, DPD queries and AI judgements '
        'are not applied. The resulting edition illustrates the collation '
        'process; it does not reproduce the complete critical XML.'
    )
    if used_collation:
        ET.SubElement(editorial, q('p')).text = (
            'The base text is written in collated form (without punctuation) '
            'because a variant could not be anchored unambiguously in the '
            'visible text.'
        )

    revision = ET.SubElement(header, q('revisionDesc'))
    change = ET.SubElement(revision, q('change'), {'when': provenance.get('retrieved', '')})
    if variants is None:
        change.text = f"Generated with {units or 0} units over {words or 0} VRI words."
    else:
        change.text = (f"Generated with {variants} variants over "
                       f"{words if words is not None else len(result.texts.get('vri', '').split())} "
                       f"VRI words.")
