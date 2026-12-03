"""Phase 5 of docs/planes/PLAN-precision-afirmaciones.md: evidence already at hand for Cᵉ and Sᵉ.

No verdict about the printed book: this only gathers, for each sampled claim of
the BJT (Cᵉ) or of the Thai (Sᵉ), what the project already holds about the
witness's copy at that site, for the dossier of phase 6.

- **Cᵉ**: Jorge's answers on the one-witness review pages
  (`editorial/*ce-sola*/decisiones.json`), matched by content — same unit,
  same visible note text, same Cᵉ page; never by note number, which every
  regeneration changes — and the corrected sheets of those pages
  (`hojas.json`) and the BJT layers (`editorial/bjt/*capa*.json`) on the same
  file and page **whose changed entry carries the claim's word** (its `raw`
  token, or its reading).  Status `registrada` (with date and origin) or
  `sin_evidencia`.
- **Sᵉ**: our copy of the Thai (`Canonical/`, the output of tipitaka.rte's
  layer-1 pipeline) against the raw extraction it comes from
  (`../tipitaka.rte/txt/Canonical/`), on the cited page: `igual`, or
  `distinto` with the differing lines and whether one carries the claim's
  word.  The chain from BUDSIR to `txt/` is not checked here; the gap is
  BUDSIR against the printed book, which has no source.
- Eᵉ: phase 4 (`scan_check_ee`), not here.

Reads only: the two neighbouring repositories are opened read-only.  The rows
are the sample mapped onto the current XML (`remap.py`,
`sample_remapped.tsv`); a claim with no current counterpart is reported as
such.

    python -m foureditions.research.precision.existing_evidence
"""
import argparse
import collections
import csv
import glob
import io
import json
import os
import re
import sys

from foureditions.apparatus import xml_notes
from foureditions.config.runtime import workspace_root
from foureditions.research.precision import copy_check as cc, matching, remap, sampling

OUT_DIR = sampling.OUT_DIR
OUT = 'existing_evidence.tsv'
COLUMNS = ['key', 'stratum', 'witness', 'status', 'kind', 'touches', 'source', 'detail']
RTE_TXT = os.path.join(os.path.dirname(workspace_root()), 'tipitaka.rte', 'txt', 'Canonical')
EDITORIAL = os.path.join(workspace_root(), 'editorial')
_PAGE = re.compile(r'^page number:\s*(\d+)\s*$')

RECORDED, NONE = 'registrada', 'sin_evidencia'
SAME, DIFFERENT = 'igual', 'distinto'
NOT_HERE = 'no aplica (fase 4)'
NO_CLAIM = 'sin afirmación actual'
NO_PAGE = 'sin página'


# ─────────────────────────────────────────────── what the claim says
def claim_words(c) -> list:
    """Letters of the words that identify the claim in the witness's copy:
    its raw token(s) at the address, else its reading.  Empty for an omission
    (the witness prints nothing there)."""
    raw = (c.get('direccion') or {}).get('raw') or ''
    words = [matching.letters(w) for w in raw.split()]
    if not any(words) and c.get('lectura'):
        words = [matching.letters(w) for w in c['lectura'].split()]
    return [w for w in words if len(w) >= 3]


def carries(text: str, words: list) -> bool:
    """Whether `text` holds every word of `words`, compared by letters."""
    if not words:
        return False
    t = matching.letters(text)
    return all(w in t for w in words)


# ─────────────────────────────────────────────── Cᵉ
def _json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def ce_decisions():
    """`{unit: [(page, note_text, answer, source)]}` from every Cᵉ review page."""
    out = collections.defaultdict(list)
    paths = sorted(glob.glob(os.path.join(EDITORIAL, '*ce-sola*', 'decisiones.json')))
    for p in paths:
        src = os.path.relpath(p, workspace_root())
        for key, v in _json(p).get('respuestas', {}).items():
            unit = key.split('|', 1)[0]
            out[unit].append((v.get('Ce'), v.get('nota_xml'), v, src))
    return out


def _bjt_file_page(c):
    """`(file, page)` of the claim's BJT sheet: the address, else the page the
    note cites, resolved as `xml_notes.page` resolves it."""
    at = (c.get('direccion') or {}).get('at')
    if at:
        m = re.match(r'^([^:#]+):(\d+)#', at)
        if m:
            return m.group(1), int(m.group(2))
    t = xml_notes.page(c)
    m = re.search(r'\(([^():]+):(\d+)\)', t.get('cita', ''))
    return (m.group(1), int(m.group(2))) if m else (None, None)


def ce_layers():
    """`{(file, page): [(seq, before, after, source)]}`: the BJT layers and the
    sheets of the Cᵉ review pages."""
    out = collections.defaultdict(list)
    for p in sorted(glob.glob(os.path.join(EDITORIAL, 'bjt', '*capa*.json'))):
        src = os.path.relpath(p, workspace_root())
        for x in _json(p).get('correcciones', []):
            out[(x['archivo'], int(x['pagina']))].append(
                (x['seq'], x.get('antes', ''), x.get('despues', ''), src))
    for p in sorted(glob.glob(os.path.join(EDITORIAL, '*ce-sola*', 'hojas.json'))):
        src = os.path.relpath(p, workspace_root())
        for key, v in _json(p).get('hojas', {}).items():
            f, n = key.rsplit('|', 1)
            for ch in v.get('cambios', []):
                out[(f, int(n))].append((ch['seq'], ch.get('copia', ''),
                                         ch.get('libro', ''), src))
    return out


def _origin(v):
    tags = [k for k in v if k.startswith('por_')]
    prov = (v.get('provenance') or {}).get('actor')
    return ', '.join(([f'por {prov}'] if prov else []) + tags) or 'a mano'


_THROUGHOUT = re.compile(r'\s+(?:similarly\s+)?throughout(?:,\s*except as noted)?\s*$')


def same_note(answered: str, current: str) -> bool:
    """The answered note text is the current one, a `throughout` aside (a
    note answered with `throughout` is written today at each demonstrated
    site without it, CLAUDE.md, `THROUGHOUT_SOLO_SITIO`)."""
    a, b = answered.strip(), current.strip()
    return a == b or _THROUGHOUT.sub('', a) == _THROUGHOUT.sub('', b)


def ce_evidence(c, decisions, layers):
    """(status, touches, source, detail) for one Cᵉ claim."""
    found, sources, touch = [], [], False
    for page, text, v, src in decisions.get(c['unidad'], []):
        if page == c['referencias'].get('Ce') and text and same_note(text, c['texto']):
            found.append(f"respuesta «{v.get('estado')}» {v.get('fecha', '')[:10]} "
                         f"({_origin(v)}) a «{text}»")
            sources.append(src)
            touch = True
    f, n = _bjt_file_page(c)
    words = claim_words(c)
    for seq, before, after, src in layers.get((f, n), []):
        if carries(before, words) or carries(after, words):
            found.append(f'{f}:{n} entrada {seq}: corregida')
            sources.append(src)
            touch = True
    found = list(dict.fromkeys(found))
    if not found:
        return NONE, '', '', f'{f}:{n}' if f else NO_PAGE
    return RECORDED, 'sí' if touch else 'no', '; '.join(dict.fromkeys(sources)), ' | '.join(found)


# ─────────────────────────────────────────────── Sᵉ
def page_lines(path, page):
    """The lines of `page` (from its `page number:` line to the next) of a
    Thai file, or None."""
    with open(path, encoding='utf-8-sig') as fh:
        lines = fh.read().replace('\r', '').split('\n')
    start = None
    for i, line in enumerate(lines):
        m = _PAGE.match(line.strip())
        if m:
            if start is not None:
                return lines[start:i]
            if int(m.group(1)) == page:
                start = i
    return lines[start:] if start is not None else None


NOTATION, LETTERS = 'notación', 'letras'
_PE = re.compile(r'\.?\s*pe\s*\.')         # the Thai abbreviation mark, however spaced


def kind_of(diff) -> str:
    """`notación` when every differing line keeps the same Pāli letters (the
    footnote-call marker `[2]-` → `2-`, spacing before `pe`), else `letras`."""
    def form(t):
        return matching.letters(_PE.sub(' ', t))
    return NOTATION if all(form(a) == form(b) for a, b in diff) else LETTERS


def compare_pages(ours, raw, words):
    """(status, kind, touches, detail) of one Thai page in our copy against `txt/`."""
    if ours is None or raw is None:
        return NO_PAGE, '', '', 'página no hallada en las dos copias'
    if ours == raw:
        return SAME, '', '', ''
    diff = [(a, b) for a, b in zip(ours, raw) if a != b]
    if len(ours) != len(raw):
        diff.append((f'{len(ours)} líneas', f'{len(raw)} líneas'))
    touch = '—' if not words else \
        ('sí' if any(carries(a, words) or carries(b, words) for a, b in diff) else 'no')
    detail = ' | '.join(f'«{b.strip()}» → «{a.strip()}»' for a, b in diff)
    return DIFFERENT, kind_of(diff), touch, detail


def _se_file_page(c):
    from foureditions.sources import se
    at = (c.get('direccion') or {}).get('at')
    if at:
        m = re.match(r'^(\d+):(\d+)#', at)
        if m:
            return se.volume(int(m.group(1))).filename, int(m.group(2))
    ref = c['referencias'].get('Se')
    file = (xml_notes._unit(c['unidad']).get('se') or {}).get('file')
    if not ref or not file:
        return None, None
    return se.volume(file).filename, int(ref.split('.')[1])


def se_evidence(c):
    from foureditions.sources import se
    f, n = _se_file_page(c)
    if f is None:
        return NO_PAGE, '', '', '', ''
    ours = page_lines(os.path.join(se.CORPUS, f), n)
    raw = page_lines(os.path.join(RTE_TXT, f), n)
    status, kind, touch, detail = compare_pages(ours, raw, claim_words(c))
    return status, kind, touch, f'{f} p. {n}', detail


# ─────────────────────────────────────────────── the sample
def run(rows):
    decisions, layers = ce_decisions(), ce_layers()
    out = []
    for r in rows:
        base = {'key': r['key'], 'stratum': r['stratum'], 'witness': r['witness']}
        if r['witness'] not in ('Ce', 'Se'):
            out.append(dict(base, status=NOT_HERE))
            continue
        if not r['remap'].startswith(remap.CONTENT):
            out.append(dict(base, status=NO_CLAIM, detail=r['remap']))
            continue
        found = cc._claim(r['unit'], r['note'], r['witness'])
        if len(found) != 1:
            out.append(dict(base, status=NO_CLAIM, detail=f'{len(found)} afirmaciones'))
            continue
        c = found[0]
        if r['witness'] == 'Ce':
            status, touch, src, detail = ce_evidence(c, decisions, layers)
            kind = ''
        else:
            status, kind, touch, src, detail = se_evidence(c)
        out.append(dict(base, status=status, kind=kind, touches=touch, source=src,
                        detail=detail))
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.parse_args(argv)
    with open(os.path.join(OUT_DIR, remap.SAMPLE_OUT), encoding='utf-8') as fh:
        rows = list(csv.DictReader(fh, delimiter='\t'))
    results = run(rows)
    buf = io.StringIO()
    w = csv.DictWriter(buf, COLUMNS, delimiter='\t', lineterminator='\n', extrasaction='ignore')
    w.writeheader()
    w.writerows(results)
    with open(os.path.join(OUT_DIR, OUT), 'w', encoding='utf-8') as fh:
        fh.write(buf.getvalue())
    print(OUT, collections.Counter((x['witness'], x['status'], x.get('kind', ''),
                                    x.get('touches', ''))
                                   for x in results).most_common())
    return 0


if __name__ == '__main__':
    sys.exit(main())
