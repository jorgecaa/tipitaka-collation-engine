#!/usr/bin/env python3
"""The page marks of the PTS (`<pb ed="P">`) and of the Thai (`<pb ed="T">`) that the VRI puts
out of place, and where the page really starts (Jorge, 2026-10-25: "fix the problem and the
related ones", after SN 4.19: the VRI marks p. 116 of SN I one passage before where it starts in the
book, and the note cites 116 for a reading that is on 115).

The VRI is not touched. This program looks, for each mark, for the **boundary** between the previous page and
the marked one in the VRI's text: where the last `K` words of page N−1 end and where
the first `K` of page N start, in a window of ±`WINDOW` words around the
mark. The boundary is taken as found only if:

  · both ends are found (resemblance ≥ `THRESHOLD`, by letters without spaces);
  · the juncture is **unique** in the window (it beats its second-best occurrence by `MARGIN`): in
    formulaic text the same phrase is there several times and, if two places match almost equally, it is not decided;
  · the two **touch**: the end of N−1 falls just before the start of N (at most
    `JUNCTURE` words of difference; a word split between two pages gives 1).

If the boundary found is not the mark's word, the mark is displaced and its
correction is written in `revision-marcas/marcas-vri.json`: the mark (edition, page, the one before) with the
words following it, the shift in collation words and the words where the page really
starts. `colacionada.walk` applies it when reading (and with it the XML, the reference table and
`verifica`), only if those words are still there.

**Control** (so that the measure can come out badly): the same rules with two ends that do NOT touch
in the book —the end of N−1 and the start of N+1—; each «boundary found» by the control is a
false positive of the method.

    python3 corrige_marcas.py --mide            # figures, real and control
    python3 corrige_marcas.py --escribe         # also writes the corrections
"""
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path
import bisect
import collections
import json
import os
import sys

sys.dont_write_bytecode = True
ROOT = workspace_root()
pass  # Package imports do not depend on the workspace directory.

from rapidfuzz import fuzz                    # noqa: E402

from foureditions.apparatus import collated as cl                      # noqa: E402
from foureditions.alignment import page_marks as M                # noqa: E402
from foureditions.alignment import references as R                       # noqa: E402
from foureditions.verification import verify as v                          # noqa: E402

K = 8               # words of each page end
WINDOW = 200       # VRI words on each side of the mark
THRESHOLD = 88         # minimum resemblance of an end
MARGIN = 6          # the juncture must beat its second-best occurrence by at least this
JUNCTURE = 1         # words of difference allowed between the end of N−1 and the start of N
MINIMUM = 20         # minimum letters of an end
CONTEXT = 4        # words kept to recognise the mark and its destination
LENGTH = 24          # words on each side with which the found boundary is confirmed
CONFIRM = 85       # minimum resemblance of that confirmation
EDGE = 6           # letters of slack of the confirmation beside the boundary
NEAR = 3           # a shift larger than this asks for more proof (formulaic text: the risk of
                    # matching another repetition of the formula grows with the distance):
FAR_THRESHOLD, FAR_MARGIN, CONFIRM_FAR = 92, 10, 90
OUTPUT = project_path('revision-marcas', 'marcas-vri.json')
_ED = {'P': 'Ee', 'T': 'Se'}


def _letters_of(words: list) -> str:
    return ''.join(v.letters(w) for w in words)


class _Window:
    def __init__(self, pal: list, a: int, b: int):
        self.a = a
        self.chunk = pal[a:b]
        self.s = ''.join(self.chunk)
        self.starts, k = [], 0
        for w in self.chunk:
            self.starts.append(k)
            k += len(w)

    def _word(self, letter: int) -> int:
        return self.a + bisect.bisect_right(self.starts, letter) - 1

    def search(self, letters: str):
        """(word where it starts, word where it ends + 1, resemblance, second resemblance)."""
        if len(letters) < MINIMUM or len(self.s) < len(letters):
            return None
        al = fuzz.partial_ratio_alignment(letters, self.s)
        if al is None:
            return None
        start = self._word(al.dest_start)
        end = self._word(max(al.dest_start, al.dest_end - 1)) + 1
        otro = self.s[:al.dest_start] + '#' * (al.dest_end - al.dest_start) + self.s[al.dest_end:]
        al2 = fuzz.partial_ratio_alignment(letters, otro)
        return start, end, al.score, (al2.score if al2 else 0.0)


def _confirm(pal: list, b: int, anterior: list, pagina: list, threshold: float = CONFIRM) -> bool:
    """Do `LENGTH` words of each page still match, on both sides of `b` —the end of the
    previous one glued to `b` on the left, the start of the marked one on the right—?"""
    ea = _letters_of(anterior[-LENGTH:])
    ep = _letters_of(pagina[:LENGTH])
    left = ''.join(pal[max(0, b - 2 * LENGTH):b])
    right = ''.join(pal[b:b + 2 * LENGTH])
    if len(left) < len(ea) // 2 or len(right) < len(ep) // 2:
        return False
    a1 = fuzz.partial_ratio_alignment(ea, left)
    a2 = fuzz.partial_ratio_alignment(ep, right)
    return bool(a1 and a2 and a1.score >= threshold and a2.score >= threshold
                and a1.dest_end >= len(left) - EDGE and a2.dest_start <= EDGE)


def border(pal: list, w: int, anterior: list, pagina: list, neighboring: tuple = None):
    """The VRI word where page `page` (its words) starts, after `anterior`
    (those of the page before), or (None, reason).

    The **whole juncture** is searched —the end of N−1 followed by the start of N— as a single
    string: in the book those letters go in a row, and in formulaic text a single end repeats
    much more than the pair. Once found (and unique in the window), the boundary is the word that
    best splits the juncture into its two ends."""
    previous_final, beginning = _letters_of(anterior[-K:]), _letters_of(pagina[:K])
    if len(previous_final) < MINIMUM or len(beginning) < MINIMUM:
        return None, 'punta corta'
    ven = _Window(pal, max(0, w - WINDOW), min(len(pal), w + WINDOW))
    j = ven.search(previous_final + beginning)
    if not j:
        return None, 'punta corta'
    start, end, sc, sc2 = j
    if sc < THRESHOLD:
        return None, 'no se encuentra'
    if sc - sc2 < MARGIN:
        return None, 'repetida en la ventana'
    best, ties = None, []
    for b in range(start, end + 1):
        e = fuzz.ratio(previous_final, ''.join(pal[start:b]))
        s = fuzz.ratio(beginning, ''.join(pal[b:end]))
        if min(e, s) < THRESHOLD:
            continue
        p = e + s
        if best is None or p > best[0] + 1e-9:
            best, ties = (p, b), [b]
        elif abs(p - best[0]) <= 1e-9:
            ties.append(b)
    if best is None:
        return None, 'las puntas no se separan'
    if len(ties) > 1:
        return (w if w in ties else None), ('hallada' if w in ties else 'frontera dudosa')
    far = abs(best[1] - w) > NEAR
    if far and (sc < FAR_THRESHOLD or sc - sc2 < FAR_MARGIN):
        return None, 'lejos y sin prueba bastante'
    if far and neighboring:
        # Moving the mark moves words from one page to the other. If it really was out of
        # place, the VRI's two pages get closer to the extent of the book's; if
        # another repetition of the formula was matched, they move apart. Far away, it is not moved if it gets worse.
        wp, wn = neighboring
        total = lambda x: abs((x - wp) - len(anterior)) + abs((wn - x) - len(pagina))
        if total(best[1]) > total(w):
            return None, 'lejos y las páginas no cuadran'
    elif far:
        return None, 'lejos y sin páginas vecinas'
    if best[1] != w and not _confirm(pal, best[1], anterior, pagina,
                                       CONFIRM_FAR if far else CONFIRM):
        return None, 'no se confirma con más texto'
    return best[1], 'hallada'


def marks_of(flow: list) -> list:
    """[(edition P/T, page, the one before, word)] where the P or T pagination changes."""
    out, prev = [], {}
    for i, x in enumerate(flow):
        for ed in ('P', 'T'):
            n = x[3].get(ed)
            if n is not None and n != prev.get(ed):
                out.append((ed, n, prev.get(ed), i))
                prev[ed] = n
    return out


def _text(file: str, ed: str, mark):
    try:
        t = (M._pts_text if ed == 'P' else M._se_text)(file, mark)
    except Exception:
        return None
    return t or None


def measure_file(file: str, sin_correcciones: bool = True):
    raw = R._raw(file)
    flow = cl.walk(raw, corrige=not sin_correcciones)
    pal = [v.letters(x[0]) for x in flow]
    result, ctrl, changes = collections.Counter(), collections.Counter(), []
    ms = marks_of(flow)
    sig = {}
    for k in range(len(ms) - 1, -1, -1):
        sig[k] = next((ms[j][3] for j in range(k + 1, len(ms)) if ms[j][0] == ms[k][0]), None)
    previa = {}
    for k, (ed, n, before, w) in enumerate(ms):
        wp = previa.get(ed)
        previa[ed] = w
        mark = R._mark(n)
        if not mark or before is None:
            continue
        neighboring = (wp, sig[k]) if wp is not None and sig[k] is not None else None
        tN = _text(file, ed, mark)
        tA = _text(file, ed, (mark[0], mark[1] - 1))
        tS = _text(file, ed, (mark[0], mark[1] + 1))
        if not tN or not tA:
            result[(ed, 'sin texto de la edición')] += 1
            continue
        pa = v.words(tA)
        b, reason = border(pal, w, pa, v.words(tN), neighboring)
        if b is None:
            result[(ed, reason)] += 1
        elif b == w:
            result[(ed, 'en su sitio')] += 1
        else:
            result[(ed, 'desplazada')] += 1
            changes.append(dict(
                archivo=file, ed=ed, n=n, antes=before, desvio=b - w,
                marca=[x[0] for x in flow[w:w + CONTEXT]],
                destino=[x[0] for x in flow[b:b + CONTEXT]],
                pagina_empieza=' '.join(v.words(tN)[:K])))
        if tS:
            bc, mc = border(pal, w, pa, v.words(tS), neighboring)
            ctrl[(ed, 'hallada' if bc is not None else mc)] += 1
    return result, ctrl, changes


def archivos() -> list:
    import glob
    return sorted({os.path.basename(f)[:-8] for f in
                   glob.glob(project_path('tipitaka-collated', 's*.mul.xml'))}
                  | set(R.UNCOLLATED_KHUDDAKA))


def main(argv: list) -> int:
    lista = [argv[argv.index('--archivo') + 1]] if '--archivo' in argv else archivos()
    total, ctrl, changes = collections.Counter(), collections.Counter(), []
    por = collections.defaultdict(collections.Counter)
    for a in lista:
        r, c, cs = measure_file(a)
        total.update(r)
        ctrl.update(c)
        changes += cs
        for (ed, k), x in r.items():
            por[(a, ed)][k] += x
        print(a, {f'{e} {k}': x for (e, k), x in sorted(r.items())}, flush=True)
    for ed in ('P', 'T'):
        n = sum(x for (e, _), x in total.items() if e == ed)
        print(f'\n{_ED[ed]}: {n} marcas')
        for (e, k), x in sorted(total.items(), key=lambda t: -t[1]):
            if e == ed:
                print(f'  {x:6d}  {k}')
        print('  control (final de N−1 con principio de N+1):',
              {k: x for (e, k), x in ctrl.items() if e == ed})
    deviation = collections.Counter((c['ed'], c['desvio']) for c in changes)
    print('\ndesvíos:', sorted(deviation.items(), key=lambda t: (t[0][0], t[0][1])))
    if '--escribe' in argv:
        os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
        with open(OUTPUT, 'w', encoding='utf-8') as fh:
            json.dump(dict(
                que='Marcas de página de la PTS (P) y la tailandesa (T) que la VRI pone fuera de '
                    'sitio, y dónde empieza la página en el texto de esa edición. Escrito por '
                    'corrige_marcas.py; lo aplica colacionada.recorre al leer. La VRI no se toca.',
                parametros=dict(K=K, VENTANA=WINDOW, UMBRAL=THRESHOLD, MARGEN=MARGIN,
                                JUNTURA=JUNCTURE, MINIMO=MINIMUM, LARGO=LENGTH,
                                CONFIRMA=CONFIRM, BORDE=EDGE, CERCA=NEAR,
                                UMBRAL_LEJOS=FAR_THRESHOLD, MARGEN_LEJOS=FAR_MARGIN,
                                CONFIRMA_LEJOS=CONFIRM_FAR),
                correcciones=changes), fh, ensure_ascii=False, indent=1)
            fh.write('\n')
        print(f'{len(changes)} correcciones → {OUTPUT}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
