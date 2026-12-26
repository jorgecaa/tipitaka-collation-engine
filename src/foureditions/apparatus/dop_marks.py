# cython: annotation_typing=False, infer_types=False, binding=True, language_level=3
"""The Dictionary of Pāli's wrong readings in the XML, as notes (post-processing, 2026-11-24)."""
from __future__ import annotations

from foureditions.accelerators import pure as _pure
_COMPILED_MODULE = _pure.load(__name__, __file__, 'foureditions.apparatus.dop_marks')

import collections
import csv
import html
import os
from pathlib import Path
import re
import sys
import unicodedata
from xml.sax.saxutils import quoteattr, escape

from foureditions.alignment import dop_references as rd
from foureditions.config.runtime import output_path, project_path

BLACKLIST = project_path('blacklist.txt')

LINE = re.compile(r"^(?P<forma>.+?)\s+\(wr\)\s+\?\s+\((?P<grado>DoP [^;)]*)"
                  r"(?:;\s*s\.v\.\s*'(?P<sv>[^']*)')?\)\s+@\s+"
                  r"(?P<eds>(?:(?:Be|Ce|Ee|Se)\s+)+)"
                  r"(?P<cita>(?P<libro>Ja|[DMSA])\s+(?P<vol>[IVX]+)\s+(?P<pag>\d+)\s*,\s*\S+)$")
ROMAN = {'I': 1, 'II': 2, 'III': 3, 'IV': 4, 'V': 5, 'VI': 6, 'VII': 7}
DEGREE = {'wr': '', 'prob. wr': 'probably ', 'perhaps wr': 'perhaps ', 'possibly wr': 'possibly '}
EDITION = {'PTS': 'Ee', 'cingalesa (BJT)': 'Ce', 'tailandesa': 'Se'}

_UNIT = re.compile(r'<note type="collation-unit"[^>]*>')
_NOTE = re.compile(r'<note type="collation" [^>]*>.*?</note>', re.S)
_ANY_NOTE = re.compile(r'<note\b[^>]*>.*?</note>', re.S)
_RDG = re.compile(r'<rdg\b[^>]*/>')
_ATTR = re.compile(r'([\w-]+)="([^"]*)"')
_DOP = re.compile(r'<note type="collation-dop"[^>]*>.*?</note>', re.S)
_WORD = re.compile(r"[^\W\d_]+")
_TAG = re.compile(r'<[^>]*>')
UNPLACED = []


def _safe_child(base_dir: str, name: str) -> Path:
    base = Path(base_dir).resolve()
    target = (base / name).resolve()
    if not target.is_relative_to(base):
        raise ValueError(f'path escapes directory {base}: {target}')
    return target


def entries(path: str = None) -> list:
    out = []
    with open(path or BLACKLIST, encoding='utf-8') as fh:
        for line in fh:
            m = LINE.match(line.strip())
            if not m:
                continue
            cita = re.sub(r',\s+', ',', m.group('cita'))
            grado = m.group('grado')[4:].strip()
            out.append({'forma': unicodedata.normalize('NFC', m.group('forma')),
                        'ediciones': tuple(m.group('eds').split()),
                        'libro': m.group('libro'), 'vol': ROMAN[m.group('vol')],
                        'pag': int(m.group('pag')), 'cita': cita, 'grado': grado,
                        'sv': (m.group('sv') or '').strip(),
                        'texto': text_of(grado, cita, (m.group('sv') or '').strip())})
    return out


def text_of(grado: str, cita: str, sv: str) -> str:
    return (f"{DEGREE.get(grado, '')}wrong reading at {cita}"
            + (f" (see s.v. '{sv}', DoP)" if sv else ' (DoP)'))


def form_matches(reading: str, forma: str) -> bool:
    clean = lambda t: re.sub(r"[’'\d]", '', t or '')
    reading, forma = clean(reading), clean(forma).strip()
    if forma.startswith('-'):
        member = rd.normalize(forma).replace('-', '').replace(' ', '')
        return bool(member) and member in rd.normalize(reading).replace('-', '').replace(' ', '')
    return rd.matches(reading, forma)


def _row_says(said: str, why: str, e: dict) -> bool:
    if form_matches(said, e['forma']):
        return True
    core = rd.normalize(said).strip('-').replace('-', '')
    if said.strip().startswith('-') or said.strip().endswith('-'):
        if len(core) >= 3 and core in rd.normalize(e['forma']).replace(' ', ''):
            return True
    cite = re.sub(r',', ', ', e['cita'])
    return e['forma'] in why and (cite in why or e['cita'] in why)


def _book_vol_page(ee: str):
    m = re.match(r'^(Ja|[DMSA])\s+([ivx]+)\s+(\d+)', ee or '')
    return (m.group(1), ROMAN[m.group(2).upper()], int(m.group(3))) if m else None


def _read(path: Path) -> str:
    with path.open(encoding='utf-16', newline='') as fh:
        return fh.read()


def _units(files: dict) -> list:
    out = []
    for f, raw in files.items():
        ms = list(_UNIT.finditer(raw))
        for i, m in enumerate(ms):
            a = dict(_ATTR.findall(m.group(0)))
            bvp = _book_vol_page(a.get('Ee', ''))
            out.append({'uid': a.get('unit'), 'file': f, 'start': m.end(),
                        'end': ms[i + 1].start() if i + 1 < len(ms) else len(raw),
                        'status': a.get('status'),
                        'book': bvp[0] if bvp else None, 'vol': bvp[1] if bvp else None,
                        'page': bvp[2] if bvp else None})
    return out


def candidates(units: list, e: dict) -> list:
    us = [u for u in units if u['book'] == e['libro'] and u['vol'] == e['vol']
          and u['page'] is not None]
    before = [u for u in us if u['page'] <= e['pag']]
    if not before:
        return []
    top = max(u['page'] for u in before)
    last = [u for u in before if u['page'] == top]
    earlier = [u for u in before if u['page'] < top]
    out = last + ([max(earlier, key=lambda u: u['page'])] if earlier and top == e['pag'] else [])
    return [u for u in out if u['status'] == 'collated']


def _base_words(raw: str, a: int, b: int) -> list:
    out = []
    pos = a
    for m in _ANY_NOTE.finditer(raw, a, b):
        out.extend(_words_in(raw, pos, m.start()))
        pos = m.end()
    out.extend(_words_in(raw, pos, b))
    return out


def _words_in(raw: str, a: int, b: int) -> list:
    out = []
    pos = a
    for m in _TAG.finditer(raw, a, b):
        out.extend((w.group(0), w.end()) for w in _WORD.finditer(raw, pos, m.start()))
        pos = m.end()
    out.extend((w.group(0), w.end()) for w in _WORD.finditer(raw, pos, b))
    return out


def _sites(words: list, phrase: str, form=True) -> list:
    n = len(phrase.split())
    out = []
    for i in range(len(words) - n + 1):
        cand = ' '.join(w for w, _ in words[i:i + n])
        ok = form_matches(cand, phrase) if form else \
            rd.normalize(cand) == rd.normalize(phrase)
        if ok:
            out.append(words[i + n - 1][1])
    return out


_PB_P = re.compile(r'<pb ed="P" n="(\d+)\.(\d+)"')


def _p_marks(raw: str) -> tuple:
    ms = [(m.start(), int(m.group(1)), int(m.group(2))) for m in _PB_P.finditer(raw)]
    return [x[0] for x in ms], [(x[1], x[2]) for x in ms]


def _on_page(sites: list, marks: dict, e: dict) -> list:
    import bisect
    out = []
    for f, s in sites:
        pos, pages = marks[f]
        i = bisect.bisect_right(pos, s) - 1
        if i >= 0 and pages[i] == (e['vol'], e['pag']):
            out.append((f, s))
    return out


def _set_aside(path: Path) -> list:
    if not path.exists():
        return []
    with path.open(encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh, delimiter='\t', quoting=csv.QUOTE_NONE))


def mark(folder: str = None, blacklist: str = None) -> dict:
    UNPLACED.clear()
    folder = folder or output_path('tipitaka-collated')
    es = entries(blacklist)
    paths = {f[:-len('.mul.xml')]: _safe_child(folder, f)
             for f in sorted(os.listdir(folder)) if f.endswith('.mul.xml')}
    files = {f: _DOP.sub('', _read(p)) for f, p in paths.items()}
    original = dict(files)
    for f in files:
        files[f] = re.sub(r'(<rdg\b[^>]*?) note="[^"]*"', r'\1', files[f])
    units = _units(files)
    marks = {f: _p_marks(raw) for f, raw in files.items()}
    rows = _set_aside(_safe_child(folder, 'REVISION-MANUAL.tsv'))
    stats = collections.Counter()
    rdg_edits = collections.defaultdict(dict)
    inserts = collections.defaultdict(list)
    for e in es:
        cands = candidates(units, e)
        covered = set()
        for u in cands:
            raw = files[u['file']]
            for nm in _NOTE.finditer(raw, u['start'], u['end']):
                head = dict(_ATTR.findall(nm.group(0)[:nm.group(0).index('>')]))
                app = re.search(r'<app [^>]*>', nm.group(0))
                p = None
                if head.get('Ee', '').count('.') == 1 and 'Ee:' not in head.get('ref-from', ''):
                    v, pg = head['Ee'].split('.')
                    p = (int(v), int(pg))
                elif app:
                    pp = dict(_ATTR.findall(app.group(0))).get('page-P', '')
                    if '.' in pp:
                        v, pg = pp.split('.')
                        p = (int(v), int(pg))
                if p != (e['vol'], e['pag']):
                    continue
                for r in _RDG.finditer(raw, nm.start(), nm.end()):
                    a = dict(_ATTR.findall(r.group(0)))
                    if a.get('wit') in e['ediciones'] and a.get('reading') \
                            and form_matches(html.unescape(a['reading']), e['forma']):
                        tag = r.group(0)[:-2].rstrip() + f' note={quoteattr(e["texto"])}/>'
                        rdg_edits[u['file']][r.start()] = (r.end(), tag)
                        covered.add(a['wit'])
        if covered:
            stats['lecturas con note'] += 1
        rest = tuple(x for x in e['ediciones'] if x not in covered)
        if not rest:
            continue
        sites = [(u['file'], s) for u in cands
                 for s in _sites(_base_words(files[u['file']], u['start'], u['end']), e['forma'])]
        wit = rest
        if len(sites) > 1:
            sites = _on_page(sites, marks, e)
        if len(sites) != 1:
            found = []
            uids = {u['uid'] for u in cands}
            for row in rows:
                ed = EDITION.get(row.get('Edición'))
                if row.get('Unidad') not in uids or ed not in rest:
                    continue
                said = re.sub(r'^\S+ᵉ\s+', '', row.get('Qué dice la nota') or '')
                if not _row_says(said, row.get('Por qué') or '', e):
                    continue
                u = next(u for u in cands if u['uid'] == row['Unidad'])
                ph = ' '.join(x for x in (row.get('Palabras de la VRI justo antes', ''),
                                          row.get('Lema (palabras de la VRI)', '')) if x)
                ss = [(u['file'], x) for x in
                      _sites(_base_words(files[u['file']], u['start'], u['end']), ph, form=False)]
                if len(ss) > 1:
                    ss = _on_page(ss, marks, e)
                if len(ss) == 1:
                    found.append((*ss[0], ed))
            if len({(f, s) for f, s, _ in found}) == 1:
                sites = [found[0][:2]]
                wit = tuple(sorted({x for _, _, x in found} | ({'Be'} & set(rest))))
            else:
                stats['sin colocar: ' + ('la forma no está una sola vez en la unidad'
                                         if cands else 'ninguna unidad con esa página')] += 1
                UNPLACED.append((e['forma'], e['cita'], e['ediciones']))
                continue
        f, s = sites[0]
        inserts[f].append((s, f'<note type="collation-dop" wit={quoteattr(" ".join(wit))}>'
                              f'{escape(e["texto"])}</note>'))
        stats['notas collation-dop'] += 1
    for f, raw in files.items():
        edits = [(a, b, t) for a, (b, t) in rdg_edits[f].items()] + \
                [(s, s, x) for s, x in inserts[f]]
        if not edits:
            new = raw
        else:
            out, pos = [], 0
            for a, b, t in sorted(edits, key=lambda x: (x[0], x[1])):
                out.append(raw[pos:a])
                out.append(t)
                pos = b
            out.append(raw[pos:])
            new = ''.join(out)
        stripped = re.sub(r'(<rdg\b[^>]*?) note="[^"]*"', r'\1', _DOP.sub('', new))
        if stripped != re.sub(r'(<rdg\b[^>]*?) note="[^"]*"', r'\1', original[f]):
            raise RuntimeError(f'{f}: los notas del DoP cambiaron algo más')
        if new != _read(paths[f]):
            tmp = _safe_child(folder, paths[f].name + '.dop.tmp')
            with tmp.open('w', encoding='utf-16', newline='') as fh:
                fh.write(new)
            tmp.replace(paths[f])
            stats['archivos reescritos'] += 1
    return dict(stats)


def main(argv: list) -> int:
    print(mark(argv[0] if argv else None), file=sys.stderr)
    return 0


def _run_as_main():
    sys.exit(main(sys.argv[1:]))


if __name__ == '__main__':
    _run_as_main()
