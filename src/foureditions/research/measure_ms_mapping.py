"""measure_ms_mapping — phases 1 and 2 of `docs/PLAN-ms-mapeo-1a1.md`, measured.

Phase 1: for each VRI book, its Mahāsaṅgīti run (`ms_books.table`), the words of both and the
doubts (`research/ms_mapping/fase1-tabla.tsv`, `fase1-dudas.tsv`).

Phase 2: each whole VRI book aligned with its run (`ms_books.book_alignment`) and each unit's
run (`ms_books.unit_runs`), compared with what the row's SuttaCentral id gives (`ms.link`):
per unit, the share of its VRI words paired with an identical Ms word, and the Ms words it
receives (`fase2-unidades.tsv`); per book, the same summed, with what was decided at the
borders (`fase2-libros.tsv`).

Phase 3: no unit receives another's text (`fase3-*.tsv`). Over every book: (1) every pair of
units whose Ms runs overlap, as legitimate (both read the same VRI words) or not; (2) in the
books of suttas, a run that holds the start of an id only another unit links; (3) in the
books of suttas, per unit, the Ms words of its run from ids it does not link (the sign of a
pairing with another repetition of a formula, or of a row's link that is not its text).

    python -m foureditions.research.measure_ms_mapping [--phase 1|2|3] [--files s0201m,…]
"""
from __future__ import annotations

import argparse
import collections
import csv
import os

from foureditions.config.runtime import project_path

OUT = project_path('research', 'ms_mapping')


def phase1():
    from foureditions.sources import ms, vri, ms_books as mb
    from foureditions.alignment import collate as co
    units = co._units()
    in_units = collections.Counter()
    seen = set()
    for i in range(len(units)):
        for x in co._vri_span(units, i) or []:
            # numbers repeat in a file (Jātaka, Apadāna…): the paragraph's text is in the key
            if (x.file, x.number, x.text) not in seen:
                seen.add((x.file, x.number, x.text))
                in_units[x.file] += len(x.text.split())
    rows = []
    for f, ids in mb.table().items():
        whole = sum(len(p.text.split()) for p in vri.paragraphs(f))
        w = sum(ms._words(s) for s in ids)
        r = w / whole if whole else 0
        rows.append([f, len(ids), ids[0] if ids else '', ids[-1] if ids else '', whole,
                     in_units[f], whole - in_units[f], w, f'{r:.3f}',
                     '' if mb.RATIO[0] <= r <= mb.RATIO[1] else 'proporción fuera de 0,8–1,25'])
    _write('fase1-tabla.tsv',
           ['Libro de la VRI', 'Ids de Ms', 'Primer id', 'Último id', 'Palabras del archivo VRI',
            'Palabras VRI en unidades', 'Palabras VRI fuera de toda unidad', 'Palabras Ms',
            'Ms/VRI (archivo)', 'Duda'], rows)
    _write('fase1-dudas.tsv', ['Tipo', 'Libro de la VRI', 'Detalle'], mb.doubts())


def _by_link(units, i, v):
    """Share of the unit's VRI letter-words identical in what `ms.link` gives, and its words."""
    from foureditions.alignment import sequences
    from foureditions.apparatus.collated import letters
    from foureditions.sources import ms
    try:
        ids = ms.link(units[i], units)[0]
    except ms.MSError:
        ids = []
    m = [w for k in ids for _, x in ms.segments(k, con_rotulos=True)
         for w in letters(x.split()) if w]
    if not m or not v:
        return 0, len(m)
    if max(len(v), len(m)) > 30 * min(len(v), len(m)):
        return None, len(m)                    # too unequal to align: counted apart
    return sum(b[2] for b in sequences.blocks(v, m)), len(m)


def phase2(files=None):
    from foureditions.alignment import collate as co
    from foureditions.apparatus.collated import letters
    from foureditions.sources import ms_books as mb
    units = co._units()
    urows, brows = [], []
    for f in files or list(mb.table()):
        al = mb.book_alignment(f)
        runs, counts, vri_of, pairs = mb.unit_runs(f, units)
        tot = collections.Counter()
        for i, (a, b) in sorted(runs.items()):
            sp = [x for x in co._vri_span(units, i) or [] if x.file == f]
            v = [w for x in sp for w in letters(x.text.split()) if w]
            # the unit's VRI words paired with an identical Ms word inside its own run
            va, vb = vri_of[i]
            own = sum(1 for t in range(va, vb) if t in pairs and a <= pairs[t] < b)
            v = al['v_words'][va:vb]                # the same tokens the pairing used
            eq_l, n_l = _by_link(units, i, v)
            urows.append([units[i]['id'], f, len(v), b - a, own,
                          f'{own / len(v):.3f}' if v else '',
                          n_l, '' if eq_l is None else eq_l,
                          '' if eq_l is None or not v else f'{eq_l / len(v):.3f}'])
            tot['units'] += 1
            tot['v'] += len(v)
            tot['own'] += own
            tot['ms'] += b - a
            tot['ok_new'] += bool(v) and own >= 0.95 * len(v)
            tot['ok_link'] += bool(v) and eq_l is not None and eq_l >= 0.95 * len(v) \
                and n_l <= 1.1 * len(v)
            tot['link_eq'] += eq_l or 0
        brows.append([f, al['vri_words'], len(pairs), f"{len(pairs) / al['vri_words']:.4f}",
                      tot['units'], tot['v'], tot['own'],
                      f"{tot['own'] / tot['v']:.4f}" if tot['v'] else '',
                      f"{tot['link_eq'] / tot['v']:.4f}" if tot['v'] else '',
                      tot['ok_new'], tot['ok_link'],
                      '; '.join(f'{k}: {n}' for k, n in sorted(counts.items()))])
        print('\t'.join(map(str, brows[-1])), flush=True)
        mb.book_alignment.cache_clear()
    _write('fase2-unidades.tsv',
           ['Unidad', 'Libro de la VRI', 'Palabras VRI', 'Palabras Ms (mapeo)',
            'Palabras VRI emparejadas (mapeo)', 'Idénticas (mapeo)', 'Palabras Ms (id)',
            'Palabras VRI emparejadas (id)', 'Idénticas (id)'], urows)
    _write('fase2-libros.tsv',
           ['Libro de la VRI', 'Palabras VRI (archivo)', 'Emparejadas (archivo)',
            'Idénticas (archivo)', 'Unidades', 'Palabras VRI en unidades',
            'Emparejadas en su tramo', 'Idénticas en unidades (mapeo)',
            'Idénticas en unidades (id)', 'Unidades ≥95 % (mapeo)', 'Unidades ≥95 % (id)',
            'Fronteras y avisos'], brows)


def phase3(files=None):
    from foureditions.alignment import collate as co
    from foureditions.sources import ms, ms_books as mb
    units = co._units()
    links = {}
    for k in range(len(units)):
        try:
            links[k] = ms.link(units[k], units)[0]
        except ms.MSError:
            links[k] = []
    by_id = collections.defaultdict(set)
    for k, ids in links.items():
        for s_ in ids:
            by_id[s_].add(k)
    overl, starts, outside, summary = [], [], [], []
    for f in files or list(mb.table()):
        al = mb.book_alignment(f)
        runs, counts, vri_of, pairs = mb.unit_runs(f, units)
        c = collections.Counter()
        # (1) overlapping runs
        order = sorted(runs, key=lambda k: runs[k])
        for n, i in enumerate(order):
            for j in order[n + 1:]:
                if runs[j][0] >= runs[i][1]:
                    break
                a, b = vri_of[i]
                x, y = vri_of[j]
                shared = x < b and a < y
                kind = 'legítimo: leen el mismo texto de la VRI' if shared else 'VIOLACIÓN'
                c[kind] += 1
                overl.append([f, units[i]['id'], units[j]['id'], runs[i][0], runs[i][1],
                              runs[j][0], runs[j][1], kind])
        # (2) a run holding the start of an id only another unit links (books of suttas)
        first_of = {}
        for q, w in enumerate(al['ms']):
            if w[4] == mb.BODY:
                first_of.setdefault(w[0], q)
        for i, (a, b) in runs.items():
            for s_, q in first_of.items():
                owners = by_id.get(s_, set())
                if a <= q < b and len(owners) == 1 and i not in owners \
                        and mb.collection(s_) not in mb.PAGED:
                    (k_,) = owners
                    shared = k_ in vri_of and vri_of[k_][0] < vri_of[i][1] \
                        and vri_of[i][0] < vri_of[k_][1]
                    # a border the two editions put apart (Mil 1 ends with «Pubbayogoti…»,
                    # mil2's first line): legitimate if the id's words in the run are few
                    # and all those paired are paired with this unit's VRI text
                    va, vb = vri_of[i]
                    tail = [m for m in range(q, b) if al['ms'][m][0] == s_]
                    mine = {t for t, m in pairs.items() if m in set(tail)}
                    border = len(tail) <= mb.MARGIN and mine and all(va <= t < vb for t in mine)
                    kind = 'legítimo: leen el mismo texto de la VRI' if shared else \
                        'la unidad dueña no tiene tramo' if k_ not in runs else \
                        'frontera desplazada: la VRI de la unidad lee esas palabras' \
                        if border else 'VIOLACIÓN'
                    c['comienzo ajeno: ' + kind] += 1
                    starts.append([f, units[i]['id'], s_, units[k_]['id'], kind])
        # (3) books of suttas: the run's Ms words from ids the unit does not link (a run is
        # bounded by its own pairs, so «pairs outside the run» is empty by construction; this
        # is what measures a pairing with another repetition, or a row's link that is not
        # the unit's text)
        for i, (a, b) in runs.items():
            if not links.get(i) or any(mb.collection(s_) in mb.PAGED for s_ in links[i]):
                continue
            foreign = collections.Counter(al['ms'][q][0] for q in range(a, b)
                                          if al['ms'][q][0] not in links[i])
            n_f = sum(foreign.values())
            if n_f:
                c['unidades con palabras de ids que no enlazan'] += 1
                c['palabras de ids que no enlazan'] += n_f
                outside.append([f, units[i]['id'], ' '.join(links[i]), b - a, n_f,
                                f'{n_f / (b - a):.3f}',
                                ' '.join(f'{k}:{v}' for k, v in foreign.most_common(4))])
        summary.append([f, len(runs)] + [c.get(k, 0) for k in (
            'legítimo: leen el mismo texto de la VRI', 'VIOLACIÓN',
            'comienzo ajeno: legítimo: leen el mismo texto de la VRI',
            'comienzo ajeno: la unidad dueña no tiene tramo',
            'comienzo ajeno: frontera desplazada: la VRI de la unidad lee esas palabras',
            'comienzo ajeno: VIOLACIÓN',
            'unidades con palabras de ids que no enlazan',
            'palabras de ids que no enlazan')])
        print('\t'.join(map(str, summary[-1])), flush=True)
        mb.book_alignment.cache_clear()
    _write('fase3-solapes.tsv', ['Libro de la VRI', 'Unidad', 'Otra unidad', 'Desde', 'Hasta',
                                 'Otra desde', 'Otra hasta', 'Tipo'], overl)
    _write('fase3-comienzos-ajenos.tsv', ['Libro de la VRI', 'Unidad', 'Id de Ms',
                                          'Unidad que enlaza ese id', 'Tipo'], starts)
    _write('fase3-ids-ajenos.tsv', ['Libro de la VRI', 'Unidad', 'Ids que enlaza',
                                    'Palabras Ms del tramo', 'De ids que no enlaza',
                                    'Proporción', 'Ids ajenos (palabras)'], outside)
    _write('fase3-resumen.tsv', ['Libro de la VRI', 'Unidades con tramo',
                                 'Solapes legítimos', 'Solapes VIOLACIÓN',
                                 'Comienzos ajenos legítimos',
                                 'Comienzos ajenos: la dueña no tiene tramo',
                                 'Comienzos ajenos: frontera desplazada',
                                 'Comienzos ajenos VIOLACIÓN',
                                 'Unidades con palabras de ids que no enlazan',
                                 'Palabras de ids que no enlazan'], summary)


# ---------------------------------------------------------------------------------------------
# Phase 4: the effect on the notes. Each published unit whose Ms changes with the book mapping
# (`collate.MS_BOOKS`) is composed twice, as the regeneration composes it (`collated.aparato`,
# without the reviewer nor a cache), with the switch off and on. What is counted: the claims of
# Ms that go and come, and the claims of the OTHER editions that go and come (the measure that
# found the 738 claims lost by `MS_SPAN`, `precision/measure_window.py`). Nothing is written to
# the published XML.

def published_units() -> list:
    """`[(unit id, book)]` of the units the regeneration composes (not in quarantine)."""
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated as cl, xml_notes
    units = co._units()
    at = {u['id'] for u in units}
    seen, out = set(), []
    for name in xml_notes.archivos():
        for u in cl.units_of(name[:-len('.mul.xml')]):
            if 'quarantine' in (u.get('flags') or []) or u['id'] in seen or u['id'] not in at:
                continue
            seen.add(u['id'])
            out.append((u['id'], u.get('book') or u['id'].split()[0]))
    return out


def changed_units() -> list:
    """`[(unit id, book, words before, words after, same text)]` of the published units whose
    Ms text the switch changes."""
    from foureditions.alignment import collate as co
    from foureditions.sources import ms_books as mb
    units = co._units()
    out = []
    for uid, book in published_units():
        i = co.locate(units, uid)
        vri_raw = ' '.join(x.text for x in (co._vri_span(units, i) or []))
        co.MS_BOOKS = False
        old = co.ms_pieces(units, i, vri_raw, {})
        co.MS_BOOKS = True
        new = co.ms_pieces(units, i, vri_raw, {})
        co.MS_BOOKS = False
        a = ' '.join(x for _, x in old or [])
        b = ' '.join(x for _, x in new or [])
        if a != b:
            out.append((uid, book, len(a.split()), len(b.split())))
    return out


def _compose(job):
    uid, way = job
    import time
    from foureditions.alignment import collate as co
    from foureditions.apparatus import collated as cl
    co.MS_BOOKS = way == 'on'
    cache = os.environ.pop('COLACIONADA_CACHE', None)
    t0 = time.time()
    try:
        out = cl.aparato(uid, review=False)
        claims = {(n.get('posicion'), n.get('lema'), s_, str(r))
                  for n in out['acta']['notas'] for s_, r in (n.get('testigos') or {}).items()}
        notes = len(out['acta']['notas'])
        err = ''
    except Exception as x:                              # kept: an error is also a result
        claims, notes, err = set(), 0, repr(x)
    finally:
        if cache is not None:
            os.environ['COLACIONADA_CACHE'] = cache
        co.MS_BOOKS = False
    return uid, way, claims, notes, err, round(time.time() - t0, 1)


def phase4(processes=4, only=None):
    import multiprocessing
    import time
    from foureditions.sources import ms_books as mb
    os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
    os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')
    t0 = time.time()
    # the runs of every book first, in this process: the workers read them from the disk cache
    for f in mb.table():
        mb.book_texts(f)
        mb.book_alignment.cache_clear()
    changed = changed_units()
    _write('fase4-unidades-cambiadas.tsv', ['Unidad', 'Libro', 'Palabras Ms antes',
                                            'Palabras Ms después'], changed)
    if only:
        changed = [c for c in changed if c[0] in only]
    print(f'{len(changed)} unidades cambian de texto de Ms ({round(time.time() - t0)} s)',
          flush=True)
    book = {u: b for u, b, *_ in changed}
    jobs = [(u, w) for u, *_ in changed for w in ('off', 'on')]
    res = collections.defaultdict(dict)
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        for n, (uid, way, claims, notes, err, sec) in enumerate(
                pool.imap_unordered(_compose, jobs), 1):
            res[uid][way] = (claims, notes, err, sec)
            if n % 50 == 0:
                print(f'  {n}/{len(jobs)} ({round(time.time() - t0)} s)', flush=True)
    rows, lost_rows, per_book = [], [], collections.defaultdict(collections.Counter)
    for uid in sorted(res):
        off, on = res[uid].get('off'), res[uid].get('on')
        if not off or not on or off[2] or on[2]:
            rows.append([uid, book[uid], '', '', '', '', '', '', (off or on)[2][:200]])
            per_book[book[uid]]['errores'] += 1
            continue
        lost, gained = off[0] - on[0], on[0] - off[0]
        c = collections.Counter()
        for (pos, lem, w, r) in lost:
            c['Ms pierde' if w == 'Ms' else 'otras pierden'] += 1
            lost_rows.append([uid, '-', pos, lem, w, r])
        for (pos, lem, w, r) in gained:
            c['Ms gana' if w == 'Ms' else 'otras ganan'] += 1
            lost_rows.append([uid, '+', pos, lem, w, r])
        per_book[book[uid]].update(c)
        per_book[book[uid]]['unidades'] += 1
        rows.append([uid, book[uid], off[1], on[1], c['Ms pierde'], c['Ms gana'],
                     c['otras pierden'], c['otras ganan'], f'{off[3]}/{on[3]}'])
    _write('fase4-unidades.tsv', ['Unidad', 'Libro', 'Notas antes', 'Notas después',
                                  'Afirmaciones de Ms que se van', 'Afirmaciones de Ms que llegan',
                                  'Afirmaciones de otras ediciones que se van',
                                  'Afirmaciones de otras ediciones que llegan',
                                  'Segundos (antes/después) o error'], rows)
    _write('fase4-afirmaciones.tsv', ['Unidad', 'Se va (-) / llega (+)', 'Posición', 'Lema',
                                      'Edición', 'Lectura'], lost_rows)
    keys = ['unidades', 'Ms pierde', 'Ms gana', 'otras pierden', 'otras ganan', 'errores']
    _write('fase4-libros.tsv', ['Libro'] + keys,
           [[b] + [per_book[b][k] for k in keys] for b in sorted(per_book)])
    tot = sum(per_book.values(), collections.Counter())
    print({k: tot[k] for k in keys}, f'{round(time.time() - t0)} s')


# ---------------------------------------------------------------------------------------------
# Phase 5: the Mahāsaṅgīti's claims under the three changes together: the book mapping
# (`collate.MS_BOOKS`), the literal check (`collated.MS_CHECKED`) and the heading rule
# (`collated.MS_HEADINGS_OUT`). Every published unit is composed once as the regeneration would
# (`collated.aparato`, without the reviewer nor a cache) and each Ms claim is listed: does it
# enter the XML, or why is it set aside. The record before is `REVISION-MANUAL.tsv` of the last
# regeneration: 1,715 Ms claims set aside by a score under 0.93, 5,982 Ms readings in the XML.

def _ms_claims(uid):
    import time
    from foureditions.apparatus import collated as cl
    cache = os.environ.pop('COLACIONADA_CACHE', None)
    t0 = time.time()
    rows, err = [], ''
    try:
        # with the reviewer, as the regeneration: the score and its threshold are applied there
        # (it reads its saved verdicts, `collated.VERDICTS`; only the regeneration writes them)
        ap = cl.aparato(uid, review=True)
        for n in ap['acta']['notas']:
            t = (n.get('testigos') or {}).get('Ms')
            q = (n.get('puntajes') or {}).get('Ms')
            if t is not None:
                rows.append((uid, n.get('posicion'), n.get('lema'), _said(t), q, 'entra', ''))
            elif 'Ms' in (n.get('apartan') or {}):
                a = n['apartan']['Ms']
                rows.append((uid, n.get('posicion'), n.get('lema'), _said(a.get('que')), q,
                             'apartada', str(a.get('por') or '')))
    except Exception as x:                              # kept: an error is also a result
        err = repr(x)
    finally:
        if cache is not None:
            os.environ['COLACIONADA_CACHE'] = cache
    return uid, rows, err, round(time.time() - t0, 1)


def _said(t):
    if isinstance(t, dict):
        if 'lectura' in t:
            return t.get('lectura') or ''
        if 'silencio' in t:
            return '(' + str(t['silencio']) + ')'
    return str(t)[:300]


def _reason(por: str) -> str:
    if por.startswith('puntaje'):
        return 'puntaje bajo el umbral'
    return por[:70]


def phase5(processes=4, only=None):
    import multiprocessing
    import time
    from foureditions.sources import ms_books as mb
    os.environ.setdefault('FOUREDITIONS_ALINEADOR', 'c')
    os.environ.setdefault('FOUREDITIONS_COLMENA', 'c')
    t0 = time.time()
    for f in mb.table():                                # the runs, from the disk cache
        mb.book_texts(f)
        mb.book_alignment.cache_clear()
    units = [u for u, _ in published_units()]
    if only:
        units = [u for u in units if u in only]
    print(f'{len(units)} unidades ({round(time.time() - t0)} s)', flush=True)
    claims, errors = [], []
    with multiprocessing.get_context('fork').Pool(processes) as pool:
        for n, (uid, rows, err, sec) in enumerate(
                pool.imap_unordered(_ms_claims, units, chunksize=4), 1):
            claims += rows
            if err:
                errors.append((uid, err[:300]))
            if n % 200 == 0:
                print(f'  {n}/{len(units)} ({round(time.time() - t0)} s)', flush=True)
    claims.sort(key=lambda r: (r[0], r[1] or 0))
    _write('fase5-afirmaciones-ms.tsv', ['Unidad', 'Posición', 'Lema', 'Ms dice', 'Puntaje',
                                         'Qué se hizo', 'Por qué'],
           [[u, p, l, d, '' if q is None else f'{q:.3f}', w, por]
            for u, p, l, d, q, w, por in claims])
    _write('fase5-errores.tsv', ['Unidad', 'Error'], errors)
    tot = collections.Counter('entra' if w == 'entra' else 'apartada: ' + _reason(por)
                              for *_, w, por in claims)
    _write('fase5-resumen.tsv', ['Qué se hizo', 'Afirmaciones de Ms'], tot.most_common())
    for k, v in tot.most_common():
        print(f'{v:>8}  {k}')
    print(f'errores: {len(errors)}; {round(time.time() - t0)} s')


def _write(name, head, rows):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh, delimiter='\t')
        w.writerow(head)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--phase', type=int, default=2)
    ap.add_argument('--files', default='')
    ap.add_argument('--units', default='', help='phase 4: only these units, comma-separated')
    ap.add_argument('--processes', type=int, default=4)
    a = ap.parse_args()
    if a.phase == 5:
        phase5(a.processes, [x.strip() for x in a.units.split(',') if x.strip()] or None)
    elif a.phase == 4:
        phase4(a.processes, [x.strip() for x in a.units.split(',') if x.strip()] or None)
    elif a.phase == 1:
        phase1()
    elif a.phase == 3:
        phase3([x for x in a.files.split(',') if x] or None)
    else:
        phase2([x for x in a.files.split(',') if x] or None)


if __name__ == '__main__':
    main()
