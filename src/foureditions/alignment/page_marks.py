#!/usr/bin/env python3
"""Do the PTS (Ee) and the Thai (Se) start their page where the VRI marks the change?

`PLAN-referencias.md`, phase 4. The reference table follows the VRI's marks (the VRI is the
master) and this program only MEASURES how much each edition's text agrees with them; it corrects
nothing. For each page mark of the PTS or of the Thai that the table carries at word `w`
of the VRI, the first `WORDS` words of three pages of that edition are searched in a window of ±`WINDOW` words around `w`:
the marked one (N), the previous (N−1) and the
next (N+1). The result of the mark is:

    la marcada empieza aquí          N is found at ≤ `NEAR` words from `w` and the neighbours are not
    empieza aquí la anterior (N−1)   it is N−1 that is found there: the mark arrives one page late
    empieza aquí la siguiente (N+1)  it is N+1: the mark arrives one page early
    empieza cerca, a k palabras      N is found, but at more than `NEAR` and less than `FAR`
    no se encuentra ninguna          none of the three meets the resemblance threshold
    ambigua                          more than one page meets it at once

**Control, so that the measure can come out badly** (Jorge, ground rules): the same procedure
on a point in the middle of the page, `SHIFT` words after the mark, where NO
page starts. Each «empieza aquí» that comes out in the control is a hit by chance (formulaic
text) and is mentally subtracted from the real result.

What is compared are letters without spaces (word division does not count), with
`rapidfuzz.partial_ratio_alignment`. The text of the PTS and of the Thai comes already normalised
from their modules (`pts.text`, `se.text`). Of the PTS only DN, MN, SN and AN are measured: the `pts` module
does not serve pages of the Khuddaka by page reference. Dhp (without PTS) neither.

    python3 medir_marcas_ee_se.py                     # everything (minutes)
    python3 medir_marcas_ee_se.py --archivo s0201m    # one file
    python3 medir_marcas_ee_se.py --escribe-avisos    # also adds the column to the table
"""
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
import bisect
import collections
import json
import os
import random
import sys

ROOT = workspace_root()
pass  # Package imports do not depend on the workspace directory.

from rapidfuzz import fuzz                    # noqa: E402

from foureditions.apparatus import collated as cl                      # noqa: E402
from foureditions.sources import pts as pts                                    # noqa: E402
from foureditions.alignment import references as R                       # noqa: E402
from foureditions.sources import se as se                                     # noqa: E402
from foureditions.verification import verify as v                          # noqa: E402

WORDS = 6        # how many words of the start of the page are searched
WINDOW = 400       # VRI words on each side of the mark
NEAR = 3           # up to here counts as «starts at the mark»
FAR = 60          # between CERCA and LEJOS it is «starts nearby»
THRESHOLD = 85         # minimum resemblance (0–100) to take a page as found
CHUNKS = 5          # consecutive chunks of `WORDS` words of the page searched by chunks
SLACK = 25        # words on each side of a chunk's expected site (different headings)
AGREEMENT = 2         # the deviations of two chunks that «agree» differ at most by this
SHIFT = 40       # the control looks at this distance after the mark
OUTPUT = project_path('informes', 'marcas-ee-se.json')


# Khuddaka: the VRI's mark carries the volume of the work, not that of the edition: it is translated to
# the PTS book (GRETIL) and to the volume of the Thai that prints it.
_PTS_KN = {'s0501': 22, 's0502': 23, 's0503': 24, 's0504': 25, 's0505': 26, 's0506': 27,
           's0507': 28, 's0508': 29, 's0509': 29, 's0510': 40, 's0511': 41, 's0512': 42,
           's0515': 36, 's0516': 37, 's0518': 54}
_SE_KN = {'s0501': 25, 's0502': 25, 's0503': 25, 's0504': 25, 's0505': 25, 's0506': 26,
          's0507': 26, 's0508': 26, 's0509': 26}


# GRETIL numbers the Cariyāpiṭaka from 1; the VRI keeps the page of the volume it shares
# with the Buddhavaṃsa (its p. 74 is GRETIL's 2; seen by comparing the start of both).
_PTS_OFFSET = {'s0512': 72}


def _pts_kn_book(file: str, mark):
    a = file[:5]
    if a == 's0517':
        return 38 if mark[0] == 1 else 39
    return _PTS_KN.get(a)


def _se_kn_volume(file: str, mark):
    a = file[:5]
    if a in _SE_KN:
        return _SE_KN[a]
    if a == 's0510':
        return 32 if mark[0] == 1 else 33
    if a in ('s0511', 's0512'):
        return 33
    if a in ('s0513', 's0514'):
        return 27 if mark[0] == 1 else 28
    return {'s0515': 29, 's0516': 30, 's0517': 31}.get(a)


def _pts_text(file: str, mark):
    if file[:3] == 's05':
        book = _pts_kn_book(file, mark)
        pag = mark[1] - _PTS_OFFSET.get(file[:5], 0)
        return pts.text(book, pag, pag) if book and pag > 0 else None
    x = pts.parse_ref(R._pts_native(file, mark))
    if getattr(x, 'kind', None) != 'page' or not getattr(x, 'resolvable', False):
        return None
    return pts.text(x.book_no, mark[1], mark[1])


def _se_text(file: str, mark):
    if file[:3] == 's05':
        vol = _se_kn_volume(file, mark)
        return se.text(vol, mark[1], mark[1]) if vol else None
    x = se.parse_ref(R._se_native(file, mark))
    if getattr(x, 'kind', None) != 'page':
        return None
    return se.text(x.volume, mark[1], mark[1])


def _beginning(text):
    if not text:
        return ''
    return ''.join(v.letters(w) for w in v.words(text)[:WORDS])


def _chunks(text):
    """The letters of `CHUNKS` consecutive chunks of `WORDS` words from the start of the page."""
    if not text:
        return []
    pals = v.words(text)
    return [''.join(v.letters(w) for w in pals[WORDS * k: WORDS * (k + 1)])
            for k in range(CHUNKS)]


class Window:
    """The VRI's letters around a word, with the map from letter to word."""

    def __init__(self, pal: list, center: int):
        self.a = max(0, center - WINDOW)
        self.b = min(len(pal), center + WINDOW)
        self.chunk = pal[self.a:self.b]
        self.s = ''.join(self.chunk)
        self.starts, k = [], 0
        for w in self.chunk:
            self.starts.append(k)
            k += len(w)

    def search(self, letters: str):
        """(absolute VRI word where it fits best, resemblance) or (None, 0)."""
        if len(letters) < 8 or len(self.s) < len(letters):
            return None, 0.0
        al = fuzz.partial_ratio_alignment(letters, self.s)
        if al is None or al.score < THRESHOLD:
            return None, al.score if al else 0.0
        return self.a + bisect.bisect_right(self.starts, al.dest_start) - 1, al.score


def classify(pal: list, w: int, paginas: dict) -> tuple:
    """`paginas`: {-1: letters, 0: letters, +1: letters}. → (class, detail)."""
    ven = Window(pal, w)
    findings = {}
    for d, letters in paginas.items():
        if not letters:
            continue
        position, score = ven.search(letters)
        if position is not None:
            findings[d] = position - w
    near = [d for d, off in findings.items() if abs(off) <= NEAR]
    if len(near) > 1:
        return 'ambigua', ''
    if near:
        d = near[0]
        return {0: 'la marcada empieza aquí', -1: 'empieza aquí la anterior (N−1)',
                1: 'empieza aquí la siguiente (N+1)'}[d], str(findings[d])
    if 0 in findings and abs(findings[0]) < FAR:
        return 'empieza cerca, a más de 3 palabras', str(findings[0])
    return 'no se encuentra ninguna', ''


def by_chunks(pal: list, w: int, chunks: dict) -> tuple:
    """Second attempt for what `classify` gives as «no se encuentra ninguna» (Jorge, 2026-10-26,
    after reading a sample: the page does start there, but carries in front a heading the VRI does not
    have —«Chapter II», the book's name, the vagga's— or writes it otherwise, and its six
    first words do not fit; and at the same time the best match of that start, searched in
    ±400 words, fell in a repeated formula further away).

    Each chunk of the page is searched **only near the site where it belongs** (±`SLACK` words), and the
    page counts as found when at least two chunks give the same deviation (± `AGREEMENT`). If the
    page has only one usable chunk, that chunk alone holds with deviation ≤ `NEAR`. The deviation is the
    median of those that agree. Returns («la marcada empieza aquí (por varios trozos)», deviation) or
    («no se encuentra ninguna», '.)"""
    findings = {}
    for d, trs in chunks.items():
        offs = []
        for k, s in enumerate(trs):
            if len(s) < 8:
                continue
            expected = w + WORDS * k
            a = max(0, expected - SLACK)
            b = min(len(pal), expected + SLACK + WORDS + 4)
            ven = Window(pal[a:b], 0)
            ven.a = a                       # absolute positions
            position, _ = ven.search(s)
            if position is not None:
                offs.append(position - expected)
        utiles = sum(1 for s in trs if len(s) >= 8)
        if not offs:
            continue
        offs.sort()
        best = None
        for o in offs:
            group = [x for x in offs if abs(x - o) <= AGREEMENT]
            if best is None or len(group) > len(best):
                best = group
        if len(best) >= 2 or (utiles == 1 and abs(best[0]) <= NEAR):
            findings[d] = sorted(best)[len(best) // 2]
    # Only «la marcada empieza aquí» is rescued. Measured with the control (the same mark shifted
    # `SHIFT` words): of what `classify` gave as «no se encuentra ninguna», this step
    # returns «here» in 64 % of the real ones and in 3 % of the control; on the other hand «nearby, at more than 3
    # words», «ambiguous» and «the previous/next» come out almost the same in the control as in the real
    # (18 % against 21 % in «nearby»): they do not separate, and stay as they were.
    if 0 in findings and abs(findings[0]) <= NEAR and \
            not any(abs(o) <= NEAR for d, o in findings.items() if d != 0):
        return 'la marcada empieza aquí (por varios trozos)', str(findings[0])
    return 'no se encuentra ninguna', ''


def measure_file(file: str, rng, pts_text=_pts_text, se_text=_se_text):
    raw = R._raw(file)
    flow = cl.walk(raw)
    pal = [v.letters(x[0]) for x in flow]
    rows, _ = R.construye(file, fast=True)
    result = collections.Counter()
    cases, todas = [], {}
    ctrl = collections.Counter()
    for f in rows:
        w = f['Palabra nº']
        for ed, col, text in (('Ee', 'Ee', pts_text), ('Se', 'Se', se_text)):
            if ed not in f['Aquí empieza'].split(', '):
                continue
            mark = R._mark(f[col])
            if not mark:
                continue
            pages, chunks = {}, {}
            for d in (-1, 0, 1):
                m = (mark[0], mark[1] + d)
                try:
                    t = text(file, m)
                    pages[d], chunks[d] = _beginning(t), _chunks(t)
                except Exception:
                    pages[d], chunks[d] = '', []
            if not pages[0]:
                result[(ed, 'sin texto de esa edición')] += 1
                todas[f'{file}|{w}|{ed}'] = ['sin texto de esa edición', '']
                continue
            kind, det = classify(pal, w, pages)
            if kind == 'no se encuentra ninguna':
                kind, det = by_chunks(pal, w, chunks)
            result[(ed, kind)] += 1
            todas[f'{file}|{w}|{ed}'] = [kind, det]
            w2 = min(len(pal) - 1, w + SHIFT)
            c2, _ = classify(pal, w2, pages)
            if c2 == 'no se encuentra ninguna':
                c2, _ = by_chunks(pal, w2, chunks)
            ctrl[(ed, c2)] += 1
            if kind != 'la marcada empieza aquí':
                cases.append(dict(archivo=file, palabra=w, edicion=ed, unidad=f['Unidad'],
                                  pagina=f[col], clase=kind, detalle=det))
    return result, ctrl, cases, todas


def measure_ce(csv_path: str) -> dict:
    """The same for the Sinhalese, over the table already made: in each row where the table says a
    page of the Sinhalese starts, does that page's text start there? The neighbouring pages
    are the two leaves beside it (the Sinhalese paginates two by two). Set apart the rows whose cut
    the table itself gives as uncertain («corte entre la palabra N y la M»)."""
    import csv
    from foureditions.sources import bjt as bjt
    with open(csv_path, encoding='utf-8-sig', newline='') as fh:
        rows = [f for f in csv.DictReader(fh) if 'Ce' in f['Aquí empieza'].split(', ')]
    por_archivo = collections.defaultdict(list)
    for f in rows:
        por_archivo[f['Archivo VRI']].append(f)
    result, ctrl = collections.Counter(), collections.Counter()
    for a, fs in por_archivo.items():
        pal = [v.letters(x[0]) for x in cl.walk(R._raw(a))]
        for f in fs:
            fich, _, pag = f['Ce'].rpartition(':')
            pag = int(pag)
            pages = {}
            for d in (-1, 0, 1):
                try:
                    pages[d] = _beginning(bjt._pages(fich)[pag + 2 * d].text)
                except Exception:
                    pages[d] = ''
            uncertain = 'corte entre' in f['Cingalesa, aviso']
            w = int(f['Palabra nº'])
            kind, _ = classify(pal, w, pages)
            c2, _ = classify(pal, min(len(pal) - 1, w + SHIFT), pages)
            k = 'corte incierto' if uncertain else 'corte exacto'
            result[(k, kind)] += 1
            ctrl[(k, c2)] += 1
    return dict(res=result, ctrl=ctrl)


_NAME = {'Ee': 'PTS', 'Se': 'tailandesa'}


def warning(ed: str, kind: str, detail: str) -> str:
    n = _NAME[ed]
    if kind == 'la marcada empieza aquí':
        return f'{ed} coincide: el texto de la {n} empieza la página aquí'
    if kind == 'la marcada empieza aquí (por varios trozos)':
        return (f'{ed} coincide: la página de la {n} está aquí (varios trozos de la página coinciden en '
                f'su sitio; el principio exacto no, por un encabezado o una grafía distintos)')
    if kind.startswith('empieza aquí la'):
        which = 'anterior (N−1)' if 'anterior' in kind else 'siguiente (N+1)'
        return f'{ed}: en el texto de la {n} aquí empieza la página {which}, no la marcada'
    if kind.startswith('empieza cerca'):
        return f'{ed}: el texto de la {n} empieza la página {int(detail):+d} palabras desde aquí'
    if kind == 'ambigua':
        return f'{ed}: ambiguo, el principio de más de una página de la {n} encaja aquí'
    if kind == 'sin texto de esa edición':
        return f'{ed}: sin comprobar, el proyecto no tiene la página de la {n}'
    return f'{ed}: sin comprobar, el principio de la página de la {n} no se encuentra en la VRI'


def write_warnings(csv_path: str, json_path: str = OUTPUT) -> int:
    """Adds to the table the column «Avisos de medida» with what this program measured. Changes
    no other cell. Returns how many rows carry a warning."""
    import csv
    marks = json.load(open(json_path, encoding='utf-8'))['marcas']
    with open(csv_path, encoding='utf-8-sig', newline='') as fh:
        rows = list(csv.DictReader(fh))
    n = 0
    for f in rows:
        parts = []
        for ed in ('Ee', 'Se'):
            r = marks.get(f"{f['Archivo VRI']}|{f['Palabra nº']}|{ed}")
            if r:
                parts.append(warning(ed, *r))
        f['Avisos de medida'] = '; '.join(parts)
        n += bool(parts)
    R.escribe(rows, csv_path)
    return n


def main(argv: list) -> int:
    if '--ce' in argv:
        path = argv[argv.index('--ce') + 1] if len(argv) > argv.index('--ce') + 1 else R.OUTPUT
        r = measure_ce(path)
        for k in ('corte exacto', 'corte incierto'):
            n = sum(x for (kk, _), x in r['res'].items() if kk == k)
            print(f'\nCe, {k}: {n} filas')
            for (kk, c), x in sorted(r['res'].items(), key=lambda t: -t[1]):
                if kk == k:
                    print(f'  {x:6d} ({100 * x / max(1, n):5.1f} %)  {c}'
                          f'     [control: {r["ctrl"].get((kk, c), 0)}]')
        return 0
    if '--escribe-avisos' in argv:
        path = argv[argv.index('--escribe-avisos') + 1] if len(argv) > argv.index(
            '--escribe-avisos') + 1 else R.OUTPUT
        print(f'{write_warnings(path)} filas con aviso → {path}')
        return 0
    import glob
    if '--archivo' in argv:
        files = [argv[argv.index('--archivo') + 1]]
    else:
        files = sorted({os.path.basename(f)[:-8] for f in
                           glob.glob(project_path('tipitaka-collated', 's*.mul.xml'))}
                          | set(R.UNCOLLATED_KHUDDAKA))
    rng = random.Random(20261025)
    total, ctrl_total, cases, by_book = collections.Counter(), collections.Counter(), [], \
        collections.defaultdict(collections.Counter)
    todas = {}
    for a in files:
        result, ctrl, cs, td = measure_file(a, rng)
        todas.update(td)
        total.update(result)
        ctrl_total.update(ctrl)
        cases += cs
        for (ed, cl_), n in result.items():
            by_book[(R._book(a), ed)][cl_] += n
        print(a, dict(result), flush=True)
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    with open(OUTPUT, 'w', encoding='utf-8') as fh:
        json.dump(dict(total={f'{e}|{c}': n for (e, c), n in total.items()},
                       control={f'{e}|{c}': n for (e, c), n in ctrl_total.items()},
                       por_libro={f'{l}|{e}': dict(c) for (l, e), c in by_book.items()},
                       casos=cases, marcas=todas), fh, ensure_ascii=False, indent=1)
    for ed in ('Ee', 'Se'):
        n = sum(x for (e, _), x in total.items() if e == ed)
        print(f'\n{ed}: {n} marcas')
        for (e, c), x in sorted(total.items(), key=lambda t: -t[1]):
            if e == ed:
                print(f'  {x:6d} ({100 * x / n:5.1f} %)  {c}'
                      f'     [control: {ctrl_total.get((e, c), 0)}]')
    print(f'\ncasos en {OUTPUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
