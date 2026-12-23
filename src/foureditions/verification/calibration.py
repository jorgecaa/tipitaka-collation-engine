#!/usr/bin/env python3
"""medir_fiabilidad — which signals predict that a note of the apparatus is true.

Steps 1 and 2 of the notes' quality control (Jorge, 2026-10-10: "those notes
should be subjected to quality control, and obtain a reliability score;
only those above the threshold enter the xml"). Here **it only measures**: the
flow is not touched and no threshold is set.

**The yardstick is the fabricated truth** (`verdad.py`): witnesses built from
the real base of a unit, with recorded alterations, passed through the production
collation (`verdad.passes`: `collate.variantes` + `tex.prune`). Of each
clause reaching the foot —a claim about a witness— it is known by
construction whether it is true:

    fiel        the note says what the fabricated witness has in that stretch
                (the reading, the omission, the abbreviation)
    no fiel     no alteration explains it (excess), or it says something other than the
                witness, or it is silent where the witness carries text

Apart, it is recorded whether the note **should have been printed**: a word division is
faithful to the witness and is not a variant. It is a different question from the score's.

And of each clause the signals the real flow would have are computed:

    revisor     the verdict of `revision.review` (confirmed / contradicted / not
                conclusive), reading the fabricated witness through the
                `ventanas` door, and its `firmness` (how many words of the context
                matched at the site)
    literal     `colacionada.second`: does the witness carry, in a row, what the note
                asserts with the base words surrounding it?
    repite      how many times the note's context appears in the base (the two
                previous words and the lemma): the repeated formula is where
                the site is lost
    clase       reading, omission, addition, inserts …pe…

    python3 medir_fiabilidad.py                 # the sample of the four nikāyas
    python3 medir_fiabilidad.py "MN 10" "SN 56.11" --semillas 1,2
    python3 medir_fiabilidad.py --tabla         # and freezes the measure in fiabilidad.json
    python3 medir_fiabilidad.py --tabla --en FILE.json    # to another file, to compare
    python3 medir_fiabilidad.py --tabla --clase omisión   # only that class; the rest of the table stays

Writes `informes/fiabilidad.jsonl` (one line per clause, with its truth and
its signals) and prints the tables.

**What this yardstick does not reach, said before reading the figures:**

- what an edition's apparatus declares (`v.l.`) is not fabricated: a fifth of
  the corpus's claims stays out;
- the reviewer, when the witness is injected, has no raw text in which to see
  the abbreviation marks: it can say nothing here of `inserts …pe…`;
- the fabricated is not the corpus: the alteration rates are those of `verdad.py`,
  and the proportion of false notes that comes out here is not that of the XML. What
  transfers is **how much each signal separates**, not how many false ones there are.
"""
from __future__ import annotations
from foureditions.config.runtime import workspace_root, project_path, module_file, resource_path

import collections
import json
import multiprocessing
import os
import sys

ROOT = workspace_root()
pass  # Package imports do not depend on the workspace directory.
os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')

OUTPUT = project_path('informes', 'fiabilidad.jsonl')

#: The sample: units of the catastro of the four nikāyas (project rule:
#: sampling measures, in DN MN SN AN), of different sizes.
SAMPLE = ('DN 9', 'DN 11', 'DN 13', 'DN 21',
           'MN 1', 'MN 10', 'MN 14', 'MN 27', 'MN 38', 'MN 118',
           'SN 12.2', 'SN 22.59', 'SN 35.28', 'SN 56.11', 'SN 22.1', 'SN 46.55',
           'AN 3.65', 'AN 4.27', 'AN 5.57', 'AN 8.30', 'AN 10.60', 'AN 7.64')
#: …and of the rest of the canon (2026-12-22, docs/PLAN-omisiones.md, phase 4): Vinaya, Khuddaka and
#: Abhidhamma, drawn at random by book, 200 to 3,500 words. Without the books where Eᵉ is out of
#: scope (docs/rules.md §3).
SAMPLE_OTHER = ('Vin IV.140', 'Vin V.85', 'Vin II.120', 'Vin VII.22', 'Vin VI.36', 'Vin II.67',
                'Vin I.6', 'Vin I.16', 'Vin II.98', 'Vin VII.29',
                'Ja 524', 'Ja 543', 'Bv 27', 'Mil 6.1.9', 'Ps 2.3', 'Ud 8.8', 'Tha-ap 546',
                'Nett 13', 'Snp 1.4', 'Thag 21.1',
                'Dhs I.1', 'Vibh I.10', 'Vibh I.14', 'Kv I.48', 'Kv I.19', 'Kv I.35')
#: Units the table is never made with: it is judged on them, with a seed of its own.
HELD_OUT = ('DN 26', 'DN 27', 'DN 8', 'MN 151', 'MN 75', 'MN 70', 'MN 146', 'MN 137',
            'SN 55.21', 'SN 35.26', 'SN 12.65', 'SN 24.8', 'SN 3.21', 'SN 35.241',
            'AN 10.23', 'AN 2.1', 'AN 10.21', 'AN 10.8', 'AN 5.45', 'AN 7.53',
            'Vin IV.73', 'Vin II.16', 'Vin V.33', 'Vin V.126', 'Vin VIII.5',
            'Ja 529', 'Bv 25', 'Mil 5.3.2', 'Tha-ap 37', 'Ud 4.5',
            'Dhs I.8', 'Vibh I.11', 'Kv I.77', 'Kv I.125')
HELD_OUT_SEED = 3
SEEDS = (1, 2)
#: With the alterations of PLAN-collate-norma (additions, `in full`, the pattern
#: of DN 4): without them the measure never fabricates a reading with one word
#: more, and those forms were calibrated only with leftovers of divisions.
NORM = True
_EDITION = {'Se': 'se', 'Ee': 'pts', 'Ce': 'bjt', 'Ke': 'ke'}   # Kᵉ: fabricated since 2026-11-20


def _ground_truth(libro, v, sig: str, base: list) -> tuple:
    """(is it faithful?, should it have been printed?, why) of the clause of `sig` in `v`.

    **Faithful** is the score's question: does the note say what the witness has
    in that stretch? What the fabricated witness carries over the lemma is rebuilt
    —the base with ALL its alterations falling inside— and compared with
    what is printed. Looking alteration by alteration, as `judge` does, does not work: an
    entry whose lemma covers two neighbouring alterations (`hi brāhmaṇa` → `hī
    vrāhmaṇa`) is correct and matches neither of the two separately.

    **Should have been printed** is another thing and is recorded apart: a word
    division or a sandhi are faithful to the witness and are not variants."""
    from foureditions.verification import ground_truth as verdad
    a0, b0 = verdad._span_of(v)
    impreso = v.readings[sig]
    touches = sorted((a for a in libro.alterations
                   if a.witness == sig and verdad._overlap(a, (a0, b0))),
                  key=lambda a: a.desde)
    if not touches:
        return False, False, 'ninguna alteración la explica'
    if any(a.desde < a0 or a.hasta > b0 for a in touches):
        # an alteration goes beyond the lemma: the stretch is not comparable whole
        return (any(a.expected_ok == 'entrada' and impreso == a.lectura for a in touches)
                or (not impreso and all(not a.lectura for a in touches)),
                True, 'alteración a caballo del lema')
    words = list(base[a0:b0])
    for a in reversed(touches):
        words[a.desde - a0:a.hasta - a0] = a.lectura.split()
    expected = ' '.join(words)
    types = '+'.join(sorted({a.tipo for a in touches}))
    debia = any(a.expected_ok in ('entrada', 'abbr') for a in touches)
    if not impreso:
        if expected:
            return False, debia, f'calla y el testigo trae texto ({types})'
        abrevia = all(a.tipo == 'abreviacion' for a in touches)
        omit = all(a.tipo != 'abreviacion' for a in touches)
        route_decision = v.silent(sig) == 'abbr.'
        if (abrevia and not route_decision) or (omit and route_decision):
            return False, debia, f'omisión y abreviación confundidas ({types})'
        return True, debia, types
    if impreso == expected:
        return True, debia, types
    return False, debia, f'lee otra cosa que el testigo ({types})'


def silences(items) -> dict:
    """siglum → the base positions its notes say it omits (not those it abbreviates)."""
    from foureditions.verification import ground_truth as verdad
    out = collections.defaultdict(set)
    for v in items:
        for sig, l in v.readings.items():
            if not l and v.silent(sig) != 'abbr.':
                out[sig].update(range(*verdad._span_of(v)))
    return out


def _valid(libro, v, sig: str, base: list, omitted: dict = None) -> tuple:
    """(is it valid?, why not) — the philological yardstick, strict on purpose
    (Jorge, 2026-10-10: "the algorithm must seek reliability, whether it is
    philologically valid… as if made by Helmer Smith").

    An apparatus entry is valid if it meets ALL of this, and failing one thing is enough:

    1. **it says what the witness has** in that stretch (`_ground_truth`);
    2. **it is a variant of reading and not of convention**: none of the
       alterations it covers is of those the apparatus resolves without an entry
       —word division, sandhi, initials, transposition, window
       surplus, the repetition of what was already said `throughout`—. An entry that
       mixes a variant with a convention is not valid either: it asserts two things and
       one is not a reading;
    3. **the lemma is exactly what varies**: not one word too many on the
       sides nor in the middle. A lemma wider than the variant forces the reader to
       look for the difference inside the note;
    4. **no alteration is split** by the lemma's edge: the entry
       would say half a variant;
    **3 and 4 in a note of several editions** (Jorge, 2026-12-23, docs/PLAN-omisiones.md, D4).
    Since 2026-12-21 each edition is collated alone and the notes that share a word are joined
    over the union of their lemmas, and a silence is cut where another's note begins
    (`collate._join_apart`). So a word of the lemma that does not vary in this witness is not one
    too many when it varies in another of the note; and an omission is not split when notes of
    the same witness say the rest of it (`omitted`, from `silences`). A lemma wider than what
    varies in any of them, and an omission told only in part, are still not valid.

    5. **the silence is rightly named**: omitting is not abbreviating. And `inserts
       pe` asserts a point, not an extent: it is valid if the witness's abbreviation
       starts just where the lemma starts.

    No Pāli form is judged here: what is convention is recorded by the
    fabricated book (`Alteracion.expected_ok`), which is what the project already decided."""
    from foureditions.verification import ground_truth as verdad
    a0, b0 = verdad._span_of(v)
    touches = sorted((a for a in libro.alterations
                   if a.witness == sig and verdad._overlap(a, (a0, b0))),
                  key=lambda a: a.desde)
    if not touches:
        return False, 'no hay variante: ninguna alteración la explica'
    if not v.readings[sig] and v.silent(sig) == 'abbr.':
        # `inserts …pe…` asserts a POINT —the witness's mark is there—, not an
        # extent (NORMA-aparato, N16): it is valid if the witness's abbreviation
        # starts just where the lemma starts, however far it reaches.
        if any(a.tipo == 'abreviacion' and a.desde == a0 for a in touches):
            return True, ''
        if any(a.tipo == 'abreviacion' for a in touches):
            return False, 'la marca del testigo no está donde la nota la pone'
        return False, 'no dice lo que el testigo tiene: no abrevia ahí'
    told = (omitted or {}).get(sig, ()) if not v.readings[sig] else ()
    if any(i not in told for a in touches for i in range(a.desde, a.hasta) if not a0 <= i < b0):
        return False, 'parte una variante por el borde del lema'
    faithful, _, por = _ground_truth(libro, v, sig, base)
    if not faithful:
        return False, 'no dice lo que el testigo tiene: ' + por.split(' (')[0]
    convention = sorted({a.tipo for a in touches if a.expected_ok not in ('entrada', 'abbr')})
    if convention:
        only = all(a.expected_ok not in ('entrada', 'abbr') for a in touches)
        return False, ('es convención, no lectura: ' if only else
                       'mezcla una variante con una convención: ') \
            + '+'.join(convention)
    # what varies in the other witnesses of the note
    cubierto = {i for a in libro.alterations if v.readings[sig] and a.witness != sig
                and a.witness in v.readings for i in range(a.desde, a.hasta)}
    for a in touches:
        cubierto.update(range(a.desde, a.hasta))
    if any(i not in cubierto for i in range(a0, b0)):
        return False, 'el lema es más ancho que la variante'
    return True, ''


def _kind(v, sig: str) -> str:
    l = v.readings[sig]
    if not l:
        return 'inserts …pe…' if v.silent(sig) == 'abbr.' else 'omisión'
    if sig in (v.complete or ()):
        return 'in full'
    if l.startswith(v.base.strip() + ' '):
        return 'adición (inserts X)'
    return 'lectura'


def unit(args) -> list:
    uid, seed = args
    try:
        from foureditions.alignment import collate as co
        from foureditions.apparatus import collated
        from foureditions.apparatus import revision as revision
        from foureditions.rendering import tex as tex
        from foureditions.verification import ground_truth as verdad
        U = co._units()
        k = co.locate(U, uid)
        base = co._for_collation(co.aparato(U, k)[0] or '')
        if not base.split():
            return [{'unidad': uid, 'error': 'sin texto base'}]
        book = verdad.fabricate(uid, base, seed=seed,
                               vecinos=verdad._neighboring(U, k), norm=NORM)
        if verdad.review(book):
            return [{'unidad': uid, 'error': 'libro mal formado'}]
        # the witnesses' sheets, for the word addresses (`verdad.sheets_of`) and the signal of
        # the address (`repetition.address_signal`)
        from foureditions.verification import repetition as _rep
        sheets = verdad.sheets_of(book)
        _rep.FABRICATED_SHEETS.clear()
        for pages in sheets.values():
            for ref, text in pages:
                _rep.FABRICATED_SHEETS[ref] = text.split()
        s = verdad.passes(book, sheets)
        # **The base is the book's, not the unit's.** With `norma=True` the
        # harness makes the base abbreviate passages and it becomes shorter; the
        # entries' positions count over that one. Reading them over the base
        # without shortening shifted the context of everything after the
        # first abbreviation (measured: 38 of 66 entries in SN 56.11).
        base = book.base
        bw = co._for_collation(base).split()
        fuera_de_sitio = sum(
            1 for v in s.printed_items
            if bw[v.position - len(v.base.split()):v.position] != v.base.split())
        if fuera_de_sitio:
            return [{'unidad': uid, 'semilla': seed, 'error':
                     f'{fuera_de_sitio} entradas con el lema fuera de su posición'}]

        # the acta the reviewer would read, and the witness fabricated through its door
        notes = []
        for n, v in enumerate(s.printed_items, 1):
            notes.append({
                'clave': str(n), 'id': n, 'n': n, 'lema': v.base.strip(),
                'posicion': v.position, 'remite': False,
                'testigos': {sig: ({'lectura': tex._claimed(v, sig, l)} if l
                                   else {'silencio': v.silent(sig)})
                             | ({'completa': True} if sig in (v.complete or ())
                                else {})
                             for sig, l in v.readings.items() if sig in _EDITION}})
        record = {'unidad': f'{uid} (fabricada)', 'base': 'vri', 'lema_base': bw,
                'loci': {}, 'notas': notes}
        windows = {_EDITION[sig]: revision._words(t)
                    for sig, t in book.witnesses.items()}
        verdict_by_key = {}
        for note in revision.review(record, windows=windows)['notas']:
            for x in note['veredictos']:
                verdict_by_key[(note['clave'], x['testigo'])] = x

        # the witness for the literal check: with and without its marks
        words = {}
        for sig, t in book.witnesses.items():
            con = [w if w == co._SENTINEL else co.canonical_sandhi(w)
                   for w in co.text_with_marks(t, base)]
            words[sig] = ([w for w in con if w != co._SENTINEL], con)
        can = [co.canonical_sandhi(w) for w in bw]
        # the letter strings for the heat check: the base by words, the witness in a row
        bl = collated.letters(bw)
        accumulated = [0]
        for w in bl:
            accumulated.append(accumulated[-1] + len(w))
        tl = {sig: collated.witness_letters(t)
              for sig, t in book.witnesses.items()}
        chain = {sig: ''.join(w) for sig, w in tl.items()}
        anchored = {sig: collated.moorings(bl, w) for sig, w in tl.items()}

        # where each witness has a note: the first and the last word of each, for `vecina`
        edges = collections.defaultdict(dict)
        for v in s.printed_items:
            for sig, l in v.readings.items():
                k = 'lectura' if l else 'silencio'
                edges[sig][('acaba', v.position)] = k
                edges[sig][('empieza', v.position - len(v.base.split()) + 1)] = k

        omitted = silences(s.printed_items)
        out = []
        for note, v in zip(notes, s.printed_items):
            length = len(v.base.split())
            a = v.position - length
            context = can[max(0, a - 2):v.position]
            repeat = sum(1 for i in range(len(can) - len(context) + 1)
                         if can[i:i + len(context)] == context) if context else 0
            for sig in note['testigos']:
                es, debia, por = _ground_truth(book, v, sig, bw)
                vale, reason = _valid(book, v, sig, bw, omitted)
                x = verdict_by_key.get((note['clave'], sig), {})
                kind = _kind(v, sig)
                heat = collated.heat(
                    a, v.position, bl, accumulated, chain[sig],
                    collated.zone_of(a, v.position, anchored[sig]))
                word = collated.second(note, sig, bw, *words[sig])
                out.append({
                    'unidad': uid, 'semilla': seed, 'testigo': sig,
                    'clase': kind, 'lema': v.base.strip()[:60],
                    'palabras_lema': length, 'verdad': es, 'debia': debia,
                    'por': por, 'dice': v.readings[sig][:80],
                    'valida': vale, 'motivo': reason,
                    'forma': collated.refine_form(
                        collated._form(v.base.strip(), v.readings[sig]),
                        a, v.position, bl,
                        ''.join(collated.letters(v.readings[sig].split())),
                        chain[sig],
                        collated.zone_of(a, v.position, anchored[sig])),
                    'revisor': x.get('veredicto', 'sin veredicto'),
                    'firmeza': x.get('firmeza'), 'origen': x.get('origen', ''),
                    # the signal against the witness's text, the same one used
                    # by the flow (`colacionada.contra_el_testigo`)
                    'literal': (collated.omission_heat(heat)
                                if kind == 'omisión' else word
                                if kind == 'inserts …pe…' else
                                collated.reading_heat(
                                    a, v.position, bl, ''.join(collated.letters(
                                        note['testigos'][sig]['lectura'].split())),
                                    chain[sig], collated.zone_of(
                                        a, v.position, anchored[sig]))),
                    'palabra_entera': word, 'repite': repeat,
                    # another note of the same witness on the word just before or after
                    'vecina': '+'.join(sorted({x for x in (
                        edges[sig].get(('acaba', a)), edges[sig].get(('empieza', v.position + 1)))
                        if x})),
                    'calor': heat,
                    'direccion': (_rep.address_signal(
                        bw, v.position, length, sig, (v.address or {}).get(sig))
                        if kind == 'lectura' else 'no aplica')})
        return out
    except Exception as e:                       # it is said, not kept silent
        return [{'unidad': uid, 'semilla': seed,
                 'error': f'{type(e).__name__}: {e}'}]


BAR = 'valida'     # what it is measured against: 'valida' (philological) or 'verdad' (faithful)


def tabla(rows: list, clave, title: str, minimum: int = 1) -> list:
    g = collections.defaultdict(lambda: [0, 0])
    for f in rows:
        g[clave(f)][0] += 1
        g[clave(f)][1] += f[BAR]
    out = [f'\n{title}', f'{"":58s}{"cláusulas":>10}{"válidas":>9}{"no":>7}'
                          f'{"% válidas":>11}']
    for k, (n, si) in sorted(g.items(), key=lambda x: -x[1][0]):
        if n >= minimum:
            out.append(f'{str(k):58s}{n:10d}{si:9d}{n - si:7d}{100 * si / n:10.1f}%')
    n = len(rows)
    si = sum(f[BAR] for f in rows)
    out.append(f'{"TOTAL":58s}{n:10d}{si:9d}{n - si:7d}{100 * si / max(1, n):10.1f}%')
    return out


def _cell(f: dict) -> tuple:
    """The signals the score is made with: those the real flow has of
    any note without going through the reviewer, which measured does not separate (with it and without
    it the curve is the same: 98.2 % and 98.1 % valid at the threshold 0.93)."""
    return (f['clase'], f['forma'], f['literal'])


SMOOTHED = 20      # cases «of the mean» added to each cell
CALIBRATED = 100     # with fewer fabricated claims, a class is not calibrated
TABLE = project_path('fiabilidad.json')


def write_class(rows: list, kind: str, uds: list, seeds: tuple) -> dict:
    """Makes again the cells of one class and leaves the others, and the mean every cell is
    smoothed toward, as they were (2026-12-22, docs/PLAN-omisiones.md, phase 4). `rehechas` keeps
    what each class made apart was measured on."""
    import datetime
    with open(TABLE, encoding='utf-8') as fh:
        table = json.load(fh)
    rows = [f for f in rows if f['clase'] == kind]
    if len(rows) < CALIBRATED:
        raise SystemExit(f'{kind}: {len(rows)} afirmaciones, menos de {CALIBRATED}: la tabla no se toca')
    cells = {k: v for k, v in table['celdas'].items() if k.split('|')[0] != kind}
    for f in rows:
        n, si = cells.get('|'.join(_cell(f)), (0, 0))
        cells['|'.join(_cell(f))] = [n + 1, si + f[BAR]]
    table['celdas'] = dict(sorted(cells.items()))
    table['clases'] = sorted({*table['clases'], kind})
    table.setdefault('rehechas', {})[kind] = {
        'fecha': datetime.date.today().isoformat(), 'unidades': list(uds), 'semillas': list(seeds),
        'afirmaciones': len(rows)}
    with open(TABLE, 'w', encoding='utf-8') as fh:
        json.dump(table, fh, ensure_ascii=False, indent=1)
    return table


#: a cell measured now on fewer claims than this keeps the ones it had, if they reached it
#: (`collated.FEW`): the engine hardly makes some false readings any more, and without their cells
#: those left in the corpus would take the score of the true ones (2026-12-23)
ENOUGH = 30


def write_table(rows: list, uds: list, seeds: tuple, to: str = None) -> dict:
    """Freezes the measure in `fiabilidad.json`, which is what the flow reads
    (`colacionada.puntaje`): how many fabricated claims there were with each
    combination of signals and how many were valid. Versioned, like everything that
    decides what enters the edition: changing it is changing the apparatus."""
    import datetime
    cells, por_clase = {}, collections.Counter()
    for f in rows:
        k = '|'.join(_cell(f))
        n, si = cells.get(k, (0, 0))
        cells[k] = [n + 1, si + f[BAR]]
        por_clase[f['clase']] += 1
    kept = {}
    if os.path.exists(TABLE):
        with open(TABLE, encoding='utf-8') as fh:
            before = json.load(fh)
        kept = {k: v for k, v in before['celdas'].items()
                if v[0] >= ENOUGH and cells.get(k, (0, 0))[0] < ENOUGH}
        cells.update(kept)
    table = {
        'qué es': 'fiabilidad de una afirmación del aparato: válidas / '
                  'fabricadas con las mismas señales (clase|forma|literal)',
        'fecha': datetime.date.today().isoformat(),
        'vara': 'validez filológica (medir_fiabilidad._valida)',
        'unidades': list(uds), 'semillas': list(seeds),
        'afirmaciones': len(rows),
        'media': sum(f[BAR] for f in rows) / len(rows),
        'suavizado': SMOOTHED,
        'clases': sorted(c for c, n in por_clase.items() if n >= CALIBRATED),
        'conservadas': sorted(kept),
        'celdas': dict(sorted(cells.items())),
    }
    with open(to or TABLE, 'w', encoding='utf-8') as fh:
        json.dump(table, fh, ensure_ascii=False, indent=1)
    return table


def curve(rows: list) -> list:
    """The score and its curve. A clause's score is the proportion of
    valid ones among those fabricated with its same signals (`_cell`), smoothed
    toward the mean so as not to believe a cell of few cases. It is fitted with one
    seed and measured with the other: a score tested on the same cases
    it was made with cannot come out badly."""
    seeds = sorted({f['semilla'] for f in rows})
    if len(seeds) < 2:
        return ['\n(la curva pide al menos dos semillas)']
    A = [f for f in rows if f['semilla'] == seeds[0]]
    B = [f for f in rows if f['semilla'] != seeds[0]]
    g = collections.defaultdict(lambda: [0, 0])
    for f in A:
        g[_cell(f)][0] += 1
        g[_cell(f)][1] += f[BAR]
    media = sum(f[BAR] for f in A) / len(A)

    def puntaje(f):
        n, si = g.get(_cell(f), (0, 0))
        return (si + 20 * media) / (n + 20)
    valid = sum(f[BAR] for f in B)
    out = [f'\nLA CURVA — puntaje ajustado con la semilla {seeds[0]}, medido '
           f'en las demás: {len(B)} cláusulas, {100 * valid / len(B):.1f} % válidas',
           f'{"umbral":>8}{"entran":>9}{"% entran":>10}{"% válidas dentro":>19}'
           f'{"no válidas dentro":>20}{"válidas fuera":>16}']
    for u in (0.0, 0.5, 0.7, 0.8, 0.85, 0.9, 0.93, 0.95, 0.97, 0.98, 0.99):
        e = [f for f in B if puntaje(f) >= u]
        if not e:
            continue
        v = sum(f[BAR] for f in e)
        out.append(f'{u:8.2f}{len(e):9d}{100 * len(e) / len(B):9.1f}%'
                   f'{100 * v / len(e):18.1f}%{len(e) - v:20d}{valid - v:16d}')
    out.append('\nLAS CELDAS, de peor a mejor (semilla de ajuste; 15 casos o más)')
    for k, (n, si) in sorted(g.items(), key=lambda x: x[1][1] / x[1][0]):
        if n >= 15:
            out.append(f'  {100 * si / n:5.1f}%  {n:5d}  {" · ".join(k)}')
    return out


def main(argv: list) -> int:
    seeds = SEEDS
    con_tabla = '--tabla' in argv
    if '--semillas' in argv:
        k = argv.index('--semillas')
        seeds = tuple(int(x) for x in argv[k + 1].split(','))
        argv = argv[:k] + argv[k + 2:]
    kind, output, to = None, OUTPUT, None
    if '--en' in argv:                  # the table to another file: the one in force stays
        k = argv.index('--en')
        to = argv[k + 1]
        argv = argv[:k] + argv[k + 2:]
        output = to[:-len('.json')] + '.jsonl'
    if '--clase' in argv:
        # its claims in a file of their own: `OUTPUT` is what the other classes were made with
        k = argv.index('--clase')
        kind = argv[k + 1]
        argv = argv[:k] + argv[k + 2:]
        output = OUTPUT[:-len('.jsonl')] + '-' + kind.split()[0] + '.jsonl'
    uds = [a for a in argv if not a.startswith('-')] or list(SAMPLE + SAMPLE_OTHER)
    jobs = [(u, s) for u in uds for s in seeds]
    rows, errors = [], []
    with multiprocessing.Pool(max(1, (os.cpu_count() or 2) - 1)) as p:
        for r in p.imap_unordered(unit, jobs):
            for f in r:
                (errors if 'error' in f else rows).append(f)
    if kind:
        rows = [f for f in rows if f['clase'] == kind]
    rows.sort(key=lambda f: (f['unidad'], f['semilla']))      # the pool returns them in any order
    os.makedirs(os.path.dirname(output), exist_ok=True)
    with open(output, 'w', encoding='utf-8') as fh:
        for f in rows:
            fh.write(json.dumps(f, ensure_ascii=False) + '\n')
    for e in errors:
        print('ERROR', e)
    print(f'{len(rows)} cláusulas de {len(jobs) - len(errors)} libros '
          f'fabricados ({len(uds)} unidades × semillas {seeds}) → {output}')
    if con_tabla:
        t = write_class(rows, kind, uds, seeds) if kind else write_table(rows, uds, seeds, to)
        print(f'{to or TABLE}: {len(t["celdas"])} celdas, clases calibradas: '
              f'{", ".join(t["clases"])}')
    fieles = sum(f['verdad'] for f in rows)
    print(f'Fieles al testigo: {fieles} ({100 * fieles / max(1, len(rows)):.1f} %). '
          'Lo que sigue se mide contra la vara filológica: VÁLIDAS.')
    for line in (tabla(rows, lambda f: f['unidad'].split()[0], 'POR NIKĀYA')
                  + tabla(rows, lambda f: f['motivo'] or 'válida',
                          'POR QUÉ NO VALE (la vara, criterio a criterio)')
                  + tabla(rows, lambda f: f['clase'], 'POR CLASE')
                  + tabla(rows, lambda f: f['forma'],
                          'POR LA FORMA DE LA ENTRADA (lema frente a lectura)')
                  + tabla(rows, lambda f: f['literal'], 'POR COMPROBACIÓN LITERAL')
                  + tabla(rows, lambda f: f['revisor'], 'POR VEREDICTO DEL REVISOR')
                  + tabla(rows, lambda f: ('1' if f['palabras_lema'] == 1 else
                                            '2-3' if f['palabras_lema'] <= 3
                                            else '4 o más'),
                          'POR PALABRAS DEL LEMA')
                  + curve(rows)):
        print(line)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
